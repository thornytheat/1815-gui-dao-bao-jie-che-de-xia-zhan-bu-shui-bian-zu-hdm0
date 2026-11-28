from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json
from .profile import wash_CLASSIFICATION, wash_BASE_CAPACITY
from .wash_shift.service import wash_reconcile_delivery
from .station_intervals.contracts import wash_Clock
from .station_intervals.service import wash_for_decision, wash_revision_chain, wash_embargo_audit, wash_clock_diagnostics, wash_cutoff_comparison
from .track_signals.service import wash_learn_geometry, wash_signal_row, wash_support_check, wash_perturbation_paths, wash_feature_quality, wash_summarize_feature_flags
from .water_forecast.service import wash_fit, wash_paired, wash_local_sensitivity, wash_measurement_uncertainty, wash_grouped_fit_effects, wash_attribution_breakdown, wash_scored_revisions, wash_low_high_accounts
from .cistern_backtest.service import wash_calibrate, wash_evaluate, wash_benchmark, wash_audit_residuals, wash_reliability_points, wash_choose_operating_threshold
from .cistern_backtest.policy import wash_select_area_calibrations
from .depot_shift.service import wash_watch, wash_conditional_population, wash_isolate_mix, wash_paired_historical_reasons, wash_observable_shift_alerts
from .fill_assignment.service import wash_build_plan, wash_judge, wash_affected, wash_reserve_sensitivity, wash_availability_impact
from .tank_log.service import wash_fingerprint

wash_DATA = Path(__file__).resolve().parents[2]/'sample_data'
wash_DEFAULT_INPUT = wash_DATA/'aquaroster-business-export.csv'
wash_DEFAULT_CLOCK = wash_DATA/'decision-window.json'


class Session:
    def __init__(self, source=wash_DEFAULT_INPUT, specification=wash_DEFAULT_CLOCK):
        payload = Path(source).read_bytes()
        raw_clock = json.loads(Path(specification).read_text(encoding='utf-8'))
        self.clock = wash_Clock(*(datetime.fromisoformat(raw_clock[key]) for key in
                             ('opened','fit_end','calibration_end','scored')), raw_clock['embargo_hours'])
        self.source = wash_reconcile_delivery(payload)
        self.replay = wash_for_decision(self.source.rows,self.clock)
        wash_training = tuple(wash_signal_row(row) for row in self.replay.fit.booked)
        cal_rows = tuple(wash_signal_row(row) for row in self.replay.calibration.booked)
        audit_rows = tuple(wash_signal_row(row) for row in self.replay.audit.booked)
        self.training = wash_training
        self.audit = audit_rows
        self.calibration_rows = cal_rows
        self.by_reference = {row.reference:row for row in self.replay.live}
        self.live_signals = {row.reference:wash_signal_row(row) for row in self.replay.live}
        self.geometry = wash_learn_geometry(wash_training)
        self.model = wash_fit(wash_training)
        self.calibration = wash_calibrate(wash_paired(self.model,cal_rows),wash_CLASSIFICATION)
        baseline = wash_benchmark([row.target for row in wash_training if not row.censored],wash_CLASSIFICATION)
        self.validation = wash_evaluate(wash_paired(self.model,audit_rows),self.calibration,baseline,wash_CLASSIFICATION)
        self.calibration_policy = wash_select_area_calibrations(wash_paired(self.model,cal_rows),
                                                                wash_paired(self.model,audit_rows),
                                                                self.live_signals.values(),self.calibration,wash_CLASSIFICATION)
        self.shift = wash_watch(wash_training,tuple(self.live_signals.values()),self.geometry)
        self.candidates = tuple(wash_judge(ticket,self.live_signals[ticket.reference],
                                      self.calibration_policy.calibration_for(ticket.area,self.calibration),
                                      wash_support_check(self.live_signals[ticket.reference],self.geometry,
                                                    {row.area for row in wash_training}),self.model)
                                for ticket in self.replay.live)
        self.data_key = wash_fingerprint({'payload':self.source.digest,'window':raw_clock,
                                     'estimator':self.model.describe(),
                                     'calibration':self.calibration_policy.signature(),'policy':'aquaroster-1'})

    def evidence(self):
        return {'source': {'delivered':self.source.delivery_count,'accepted':len(self.source.rows),
                            'rejected':len(self.source.rejected),'digest':self.source.digest},
                'replay':wash_embargo_audit(self.replay),'validation':self.validation.public(),
                'model':self.model.describe(),'calibration':self.calibration.public(),
                'area_calibration':self.calibration_policy.public(),
                'geometry':self.geometry.inspect(),'shift':self.shift.public(),'as_of':self.clock.scored.isoformat()}

    def diagnostics(self):
        incoming = tuple(self.live_signals.values())
        evaluation = wash_paired(self.model,self.audit)
        return {'timeline':wash_clock_diagnostics(self.source.rows,self.replay,self.clock),
                'training_support':wash_feature_quality(self.training,self.geometry),
                'training_residuals':wash_grouped_fit_effects(self.model,self.training),
                'projection_boundaries':wash_low_high_accounts(self.model,incoming),
                'shift_alerts':wash_observable_shift_alerts(incoming,self.training,self.geometry),
                'flagged_signals':wash_summarize_feature_flags(incoming,self.geometry,{row.area for row in self.training}),
                'residuals':wash_audit_residuals(evaluation,self.calibration),
                'reliability':wash_reliability_points(evaluation,self.calibration),
                'operating_threshold':wash_choose_operating_threshold(wash_paired(self.model,self.calibration_rows),self.calibration),
                'outlier_reasons':wash_paired_historical_reasons(incoming,self.geometry,self.training),
                'audited_records':wash_scored_revisions(self.model,self.audit),
                'conditional_drift':wash_conditional_population(self.shift,self.training,incoming),
                'composition':wash_isolate_mix(self.training,incoming),
                'capacity_sensitivity':wash_reserve_sensitivity(self.candidates,wash_BASE_CAPACITY,()),
                'area_impact':wash_availability_impact(self.candidates,wash_BASE_CAPACITY)}

    def preview(self, capacity=wash_BASE_CAPACITY, unavailable=()):
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable))}
        plan = wash_build_plan(self.candidates,capacity,scenario['unavailable'])
        key = wash_fingerprint({'source':self.data_key,'scenario':scenario})
        return key, plan, scenario

    def document(self, capacity=wash_BASE_CAPACITY, unavailable=()):
        key,plan,scenario = self.preview(capacity,unavailable)
        return {'scenario':scenario,'fingerprint':key,'summary':plan.summary(),
                'queue':[wash_item.public() for wash_item in plan.queue], 'evidence':self.evidence()}

    def explain(self, reference):
        source = self.by_reference[reference]
        ticket = next(wash_item for wash_item in self.candidates if wash_item.reference==reference)
        wash_entry = next(row for row in self.calibration_policy.areas if row.area==ticket.area)
        return {**ticket.public(),'record':source.public(),
                'calibration':{**wash_entry.public(),'applied':round(ticket.prediction,6),
                               'raw_forecast':round(self.model.predict(self.live_signals[reference].number),6)},
                'revisions':wash_revision_chain(self.source.rows,reference,self.clock.scored),
                'sensitivity':wash_local_sensitivity(self.model,self.live_signals[reference]),
                'measurement_bounds':wash_measurement_uncertainty(self.model,wash_perturbation_paths(source,self.geometry)),
                'importance':wash_attribution_breakdown(self.model,self.live_signals[reference]),
                'cutoff_transition':wash_cutoff_comparison(self.source.rows,reference,self.clock.calibration_end,self.clock.scored)}

    def rejection_manifest(self):
        return [asdict(wash_item) for wash_item in self.source.rejected]

    def difference(self, capacity, unavailable):
        before = self.preview()[1]
        after = self.preview(capacity,unavailable)[1]
        return {'before':before.summary(),'after':after.summary(),'changed':wash_affected(before,after)}

from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class wash_Calibration:
    bias: float
    slope: float
    radius: float
    count: int
    status: str
    classification: bool

    def apply(self, forecast):
        value = self.bias + self.slope * forecast
        return max(0., min(1., value)) if self.classification else max(0., value)

    def band(self, forecast):
        adjusted = self.apply(forecast)
        low = max(0., adjusted - self.radius)
        high = min(1., adjusted + self.radius) if self.classification else adjusted + self.radius
        return low, high

    def public(self):
        return dict(offset=self.bias, scale=self.slope, residual_width=self.radius,
                    samples=self.count, status=self.status)

@dataclass(frozen=True, slots=True)
class wash_AreaCalibration:
    area: str
    calibration: wash_Calibration
    source: str
    reference_samples: int
    borrowed_samples: int
    holdout_samples: int
    drift: float | None
    tolerance: float
    selected_loss: float | None
    incumbent_loss: float | None
    selected_underestimates: int | None
    incumbent_underestimates: int | None
    rejected: tuple[str, ...]

    def public(self):
        return {'area': self.area, 'source': self.source,
                'offset': self.calibration.bias, 'scale': self.calibration.slope,
                'samples': self.calibration.count, 'reference_samples': self.reference_samples,
                'borrowed_samples': self.borrowed_samples, 'holdout_samples': self.holdout_samples,
                'drift': None if self.drift is None else round(self.drift, 6),
                'tolerance': self.tolerance,
                'selected_loss': None if self.selected_loss is None else round(self.selected_loss, 6),
                'incumbent_loss': None if self.incumbent_loss is None else round(self.incumbent_loss, 6),
                'selected_underestimates': self.selected_underestimates,
                'incumbent_underestimates': self.incumbent_underestimates,
                'rejected': list(self.rejected)}

    def signature(self):
        return (self.area, self.source, round(self.calibration.bias, 6), round(self.calibration.slope, 6),
                round(self.calibration.radius, 6))


@dataclass(frozen=True, slots=True)
class wash_CalibrationPolicy:
    areas: tuple[wash_AreaCalibration, ...]
    tolerance: float
    composition_shift: float
    composition_only: bool

    def calibration_for(self, area, fallback):
        for wash_entry in self.areas:
            if wash_entry.area == area:
                return wash_entry.calibration
        return fallback

    def public(self):
        return {'areas': [wash_entry.public() for wash_entry in self.areas],
                'tolerance': self.tolerance,
                'composition_shift': round(self.composition_shift, 6),
                'composition_only': self.composition_only}

    def signature(self):
        return tuple(wash_entry.signature() for wash_entry in self.areas)


@dataclass(frozen=True, slots=True)
class wash_Validation:
    metric: str
    model: float | None
    baseline: float | None
    count: int
    positive: int
    covered: int
    average_precision: float | None
    strata: tuple[dict, ...]

    def public(self):
        return {'metric': self.metric, 'model': self.model, 'baseline': self.baseline,
                'count': self.count, 'positives': self.positive, 'covered': self.covered,
                'average_precision': self.average_precision, 'strata': list(self.strata)}

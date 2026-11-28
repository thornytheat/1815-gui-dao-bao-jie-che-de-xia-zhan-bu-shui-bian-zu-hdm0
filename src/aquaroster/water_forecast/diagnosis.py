from statistics import mean, median
from .service import wash_paired


def wash_error_band(model, rows):
    wash_guesses = wash_paired(model,rows)
    wash_errors = sorted(abs(prediction-wash_record.target) for prediction,wash_record in wash_guesses if wash_record.target is not None and not wash_record.censored)
    if not wash_errors:
        return {'count':0,'mean':None,'median':None,'maximum':None}
    return {'count':len(wash_errors),'mean':mean(wash_errors),'median':median(wash_errors),'maximum':wash_errors[-1]}


def wash_stable_slice(model, rows):
    wash_bulk = wash_paired(model,rows)
    wash_worst = max((abs(prediction-model.predict(wash_item.number)) for prediction,wash_item in wash_bulk),default=0.)
    return {'samples':len(wash_bulk),'singleton_delta':wash_worst,'passed':wash_worst<=1e-8}

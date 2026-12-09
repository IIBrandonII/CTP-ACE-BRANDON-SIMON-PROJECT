from math import radians, sin, cos, asin, sqrt, isfinite
WEIGHTS=(25,20,20,15,10,10)
METRICS=('Child pedestrian safety','School violence & bullying','Cafeteria health & sanitation','General traffic safety','Environmental conditions','Perceived school safety')
def score(values):
    if len(values)!=6: raise ValueError('Expected six metrics')
    if any(v is not None and (isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=100 or not isfinite(v)) for v in values): raise ValueError('Metric outside 0–100')
    return None if None in values else round(sum(w*v for w,v in zip(WEIGHTS,values))/100,1)
def band(v):
    if v is None:return 'Insufficient data'
    return next(label for threshold,label in [(85,'Lowest measured risk'),(70,'Lower measured risk'),(55,'Moderate measured risk'),(40,'Elevated measured risk'),(0,'Highest measured risk')] if v>=threshold)
def distance_m(a,b,c,d):
    lat1,lat2=radians(a),radians(c); x=sin((lat2-lat1)/2)**2+cos(lat1)*cos(lat2)*sin(radians(d-b)/2)**2
    return 6371008.8*2*asin(sqrt(min(1,x)))

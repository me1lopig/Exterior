import pytest
from motor import evaluate, METHODS, GROUPS
D=dict(p0=300,p1=400,u0=100,se=100,soil='Arcilla',structure='No cementado ni fisurado',saturation='Saturado')
CASES=[('LAB-IP',dict(wl=50,wp=20),30),('LAB-IL',dict(wl=50,wp=20,w=35),.5),('CPT-QT',dict(qc=5000,u2=200,a=.8,conetest='CPTu u2 saturado, calibrado y corregido'),5040),('DMT-ID',D,.5),('DMT-OCR',D,1),('DMT-SU',D,22),('DMT-ED',D,3.47),('DMT-M',D,(.14+2.36*0.301029995664)*3.47),('DMT-K0',D,(2/1.5)**.47-.6),('LAB-GAMMA',dict(gs=2.65,sr=1,e=.65),9.80665*2),('LAB-OCR',dict(pc=300,se=100),3),('LAB-SU-SK',dict(ip=20,se=100,soil='Arcilla',history='NC',saturation='Saturado'),18.4),('CPT-SU',dict(qt=1600,sv=100,nk=15,soil='Arcilla',saturation='Saturado'),100),('CPT-PHI',dict(qt=10000,se=100,soil='Arena limpia',structure='No cementado ni fisurado'),40.695531),('PMT-SU',dict(pl=.65,ph=.1,np=5.5,soil='Arcilla',saturation='Saturado'),100),('VST-SU',dict(diam=.1,height=.2,torque=.003665191429,soil='Arcilla',saturation='Saturado'),1),('SPT-E',dict(n60=20,soil='Arena limpia',history='NC'),20.265),('SEIS-G0',dict(vs=200,gamma=19.6133),80),('LAB-CC',dict(wl=50,soil='Arcilla',history='NC'),.36),('LAB-CH',dict(cv=1e-7,khkv=3,soil="Arcilla"),3e-7),('CPT-K',dict(ic=2),7.4473197e-6),('K0-NC',dict(phi=30,soil='Arena limpia',history='NC',structure='No cementado ni fisurado'),.5),('K0-OC',dict(phi=30,ocr=4,soil='Arena limpia',history='OC',structure='No cementado ni fisurado'),1),('PLATE-K',dict(q=100,settle=5,width=.3),20),('PLATE-RATIO',dict(ev1=40,ev2=80),2),('CBR-E',dict(cbr=5,kfactor=10),50),('UNSAT-CA',dict(chi=.5,suction=100,phi=45,saturation='No saturado'),50),('ROCK-IS50',{'is':2,'de':50},2),('ROCK-UCS',dict(is50=2,factor=20),40),('DMT-PMT',dict(ed=20),8),('CPT-IC-QT',dict(qt=1100,sv=100,se=100,fs=10),(2.47**2+1.22**2)**.5),('CPT-IC-QTN',dict(qtn=100,fr=1),(1.47**2+1.22**2)**.5),('DMT-PHI',dict(p0=300,p1=900,u0=100,se=20,soil='Arena limpia'),40.5)]
S=dict(nraw=1,soil='Arcilla',saturation='Saturado',sptmatch='Procedimiento y geología compatibles; contrastado con resistencia medida')
R=dict(gsi=60,disturb=0,isotropy='Homogéneo e isótropo a escala de análisis')
CASES += [('SPT-SU-LIN',S,6.0795),('SPT-SU-POW',S,29.38425),('ROCK-ERM-2002',R|{'gsi':50,'sigci':100},10000),('ROCK-ERM-2006',R|{'ei':10000},5200)]
@pytest.mark.parametrize('mid,x,want',CASES)
def test_reference(mid,x,want):
    r=evaluate(mid,x,True);assert r['valor']==pytest.approx(want,rel=1e-5),r
@pytest.mark.parametrize('mid',list(METHODS))
def test_missing(mid): assert evaluate(mid,{},True)['valor'] is None
@pytest.mark.parametrize('mid,x', [('DMT-OCR',D|{'p1':600}),('DMT-SU',D|{'saturation':'No saturado'}),('SPT-E',dict(n60=20,soil='Arena limpia',history='Desconocido')),('CPT-K',dict(ic=1)),('CPT-K',dict(ic=4.01)),('LAB-IP',dict(wl=20,wp=30)),('CPT-QT',dict(qc=5000,u2=200,a=1.2,conetest='CPTu u2 saturado, calibrado y corregido')),('PLATE-K',dict(q=100,settle=0,width=.3)),('LAB-CC',dict(wl='nan',soil='Arcilla',history='NC'))])
def test_reject(mid,x): assert evaluate(mid,x,True)['valor'] is None
@pytest.mark.parametrize('mid,x,want',CASES)
def test_confirm(mid,x,want): assert evaluate(mid,x,False)['valor'] is None

def test_catalog():
    assert {m.group for m in METHODS.values()}==set(range(1,13))
    assert {m.id for m in METHODS.values()}=={m for m,_,_ in CASES}

def test_dmt_override():
    x=D|{'se':10}; assert evaluate('DMT-M',x,True)['valor']==pytest.approx((.32+2.18*1.30102999566)*3.47)

def test_cpt_k_boundary():
    assert evaluate('CPT-K',{'ic':3.27},True)['valor']==pytest.approx(10**(.952-3.04*3.27))
    assert evaluate('CPT-K',{'ic':4},True)['valor']==pytest.approx(1e-10)

def test_spt_local_block():
    assert evaluate('SPT-SU-LIN',S|{'sptmatch':'No comprobado'},True)['valor'] is None
    assert evaluate('SPT-SU-POW',S|{'nraw':31},True)['valor'] is None

def test_rock_scale():
    assert evaluate('ROCK-ERM-2006',R|{'ei':10000,'isotropy':'Discontinuidades dominantes / desconocido'},True)['valor'] is None
    assert evaluate('ROCK-ERM-2002',R|{'sigci':200},True)['valor']==pytest.approx(evaluate('ROCK-ERM-2002',R|{'sigci':100},True)['valor'])

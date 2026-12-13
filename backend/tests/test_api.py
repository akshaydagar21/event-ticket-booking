import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timedelta, timezone
from app import create_app

@pytest.fixture
def setup(tmp_path):
    c=TestClient(create_app(str(tmp_path/'test.sqlite3'), 'test-secret-at-least-32-bytes-long', 'admin@example.com', 'admin-password'))
    def login(email,password):
        return {'Authorization':'Bearer '+c.post('/api/auth/login',json={'email':email,'password':password}).json()['token']}
    for email in ['user@example.com','other@example.com']:
        assert c.post('/api/auth/register',json={'email':email,'password':'password123'}).status_code==201
    return c,login('admin@example.com','admin-password'),login('user@example.com','password123'),login('other@example.com','password123')

def event(c,a,**changes):
    data=dict(code='EV1',name='Music night',venue='Delhi',category='concert',date=(datetime.now(timezone.utc)+timedelta(days=2)).isoformat(),price=125.50,seats=5)
    data.update(changes)
    return c.post('/api/events',json=data,headers=a)

def test_auth(setup):
    c,a,u,o=setup
    assert c.get('/api/events').status_code==401
    assert event(c,u).status_code==403
    assert c.post('/api/auth/login',json={'email':'user@example.com','password':'wrong'}).status_code==401
    assert c.post('/api/auth/register',json={'email':'user@example.com','password':'password123'}).status_code==409

def test_events(setup):
    c,a,u,o=setup
    e=event(c,a); assert e.status_code==201
    i=e.json()['id']; assert event(c,a).status_code==409
    assert event(c,a,code='EV2').status_code==201
    assert c.put(f'/api/events/{i}',headers=a,json={'code':'EV2'}).status_code==409
    assert len(c.get('/api/events/search?name=music&minPrice=100&maxPrice=130',headers=u).json())==2
    assert c.post(f'/api/events/{i}/add-seats',headers=a,json={'seats':3}).json()['seats']==8
    assert c.delete(f'/api/events/{i}',headers=a).status_code==204

@pytest.mark.parametrize('count',[0,-1,1.5,6,True,'2'])
def test_invalid_booking(setup,count):
    c,a,u,o=setup; i=event(c,a).json()['id']
    assert c.post(f'/api/events/{i}/book',headers=u,json={'tickets':count}).status_code in (400,422)
    assert c.get('/api/events',headers=u).json()[0]['seats']==5

def test_booking_cancel(setup):
    c,a,u,o=setup; i=event(c,a).json()['id']
    b=c.post(f'/api/events/{i}/book',headers=u,json={'tickets':2}); assert b.status_code==201
    assert b.json()['totalPrice']==251; j=b.json()['id']
    assert c.get('/api/events',headers=u).json()[0]['seats']==3
    assert c.put(f'/api/events/{i}',headers=a,json={'price':200}).status_code==200
    assert c.get('/api/bookings/me',headers=u).json()[0]['totalPrice']==251
    assert c.post(f'/api/bookings/{j}/cancel',headers=o).status_code==403
    assert c.post(f'/api/bookings/{j}/cancel',headers=u).status_code==200
    assert c.post(f'/api/bookings/{j}/cancel',headers=u).status_code==409
    assert c.get('/api/events',headers=u).json()[0]['seats']==5

def test_past(setup):
    c,a,u,o=setup; i=event(c,a,date='2020-01-01T00:00:00Z').json()['id']
    assert c.post(f'/api/events/{i}/book',headers=u,json={'tickets':1}).status_code==400
    assert c.get('/api/events',headers=u).json()==[]

def test_concurrent(setup):
    from concurrent.futures import ThreadPoolExecutor
    c,a,u,o=setup; i=event(c,a).json()['id']
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda h:c.post(f'/api/events/{i}/book',headers=h,json={'tickets':4}).status_code,[u,o]))
    assert sorted(results)==[201,400]

def test_cancel_after_start_and_delete_guard(setup):
    c,a,u,o=setup; i=event(c,a).json()['id']
    j=c.post(f'/api/events/{i}/book',headers=u,json={'tickets':1}).json()['id']
    assert c.delete(f'/api/events/{i}',headers=a).status_code==409
    assert c.put(f'/api/events/{i}',headers=a,json={'date':'2020-01-01T00:00:00Z'}).status_code==200
    assert c.post(f'/api/bookings/{j}/cancel',headers=u).status_code==400
    assert c.get('/api/bookings/me',headers=u).json()[0]['status']=='confirmed'
    assert c.get('/api/bookings/me',headers=o).json()==[]

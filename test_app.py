"""Integration checks use a temporary database and generated test bytes only."""
import io
import os
import tempfile
import unittest

temporary = tempfile.TemporaryDirectory()
os.environ['DATA_DIR'] = temporary.name
os.environ['APP_ORIGIN'] = 'http://localhost:8000'
os.environ['APP_ENV'] = 'test'
from fastapi.testclient import TestClient
from PIL import Image
import app as service

HEADERS = {'origin':'http://localhost:8000', 'x-tonefield':'1'}


class WorkflowTest(unittest.TestCase):
    def client(self):
        return TestClient(service.app, headers=HEADERS)

    def signup(self, email, role):
        client = self.client()
        response = client.post('/api/register', json={'email':email,'password':'a-long-test-password','role':role})
        self.assertEqual(response.status_code,201,response.text)
        return client

    def test_real_inventory_workflow_and_access(self):
        public = self.client()
        self.assertEqual(public.get('/api/products').json(), [])
        self.assertEqual(public.get('/api/owner/products').status_code,401)
        customer = self.signup('customer@example.test','customer')
        self.assertEqual(customer.get('/api/admin/stores').status_code,403)
        self.assertEqual(customer.post('/api/owner/products',json={}).status_code,403)
        self.assertEqual(public.post('/api/register',json={'email':'rogue@example.test','password':'a-long-test-password','role':'admin'}).status_code,422)
        self.assertEqual(public.post('/api/login',headers={'origin':'https://attacker.example'},json={}).status_code,403)
        owner = self.signup('owner@example.test','owner')
        other = self.signup('other@example.test','owner')
        store = {'name':'검증용 매장','address':'서울 마포구 테스트로 12','phone':'02-000-0000','hours':'11:00–20:00','description':'테스트'}
        store_id = owner.put('/api/owner/store',json=store).json()['id']
        other.put('/api/owner/store',json=store)
        bad = owner.post('/api/owner/images',files={'file':('bad.jpg',b'not an image','image/jpeg')})
        self.assertEqual(bad.status_code,422)
        buf = io.BytesIO()
        Image.new('RGB',(20,20),'white').save(buf,format='PNG')
        photo = owner.post('/api/owner/images',files={'file':('test.png',buf.getvalue(),'image/png')})
        self.assertEqual(photo.status_code,201,photo.text)
        p={'name':'검증용 상품','description':'설명','price':19900,'category':'상의','gender':'공용','color':'화이트','color_hex':'#ffffff','style':'캐주얼','mood':'깔끔한','texture':'매트한','sizes':'M L','stock':2,'active':True,'image_id':photo.json()['id']}
        created = owner.post('/api/owner/products',json=p)
        self.assertEqual(created.status_code,201,created.text)
        product_id=created.json()['id']
        self.assertEqual(other.post('/api/owner/products',json=p).status_code,403)
        self.assertEqual(other.put('/api/owner/products/'+str(product_id),json=p).status_code,403)
        self.assertEqual(public.get('/api/products').json(),[])
        self.assertEqual(public.get('/api/products/'+str(product_id)).status_code,404)
        self.assertEqual(owner.patch('/api/admin/stores/'+str(store_id),json={'status':'approved','note':'ok'}).status_code,403)
        with service.db() as conn:
            conn.execute("INSERT INTO users(email,password,role) VALUES (?,?,'admin')",('admin@example.test',service.password_hash('a-long-test-password')))
        admin=self.client()
        self.assertEqual(admin.post('/api/login',json={'email':'admin@example.test','password':'a-long-test-password'}).status_code,200)
        self.assertEqual(admin.patch('/api/admin/stores/'+str(store_id),json={'status':'approved','note':'검토 완료'}).status_code,200)
        self.assertEqual(len(public.get('/api/products').json()),1)
        self.assertEqual(public.post('/api/measurements',json={'event':'catalog_view'}).status_code,401)
        self.assertEqual(owner.post('/api/measurements',json={'event':'catalog_view'}).status_code,403)
        self.assertEqual(customer.post('/api/measurements',json={'event':'catalog_view'}).status_code,201)
        self.assertEqual(customer.post('/api/measurements',json={'event':'catalog_view'}).status_code,201)
        self.assertEqual(customer.post('/api/measurements',json={'event':'store_contact','product_id':product_id}).status_code,201)
        self.assertEqual(customer.post('/api/measurements',json={'event':'store_contact','product_id':999999}).status_code,404)
        now=int(service.time.time())
        exported=admin.get('/api/admin/metrics.csv',params={'start':now-60,'end':now+60})
        self.assertEqual(exported.status_code,200)
        self.assertIn('authenticated_customers,1,1',exported.text)
        self.assertNotIn('customer@example.test',exported.text)
        self.assertEqual(customer.get('/api/admin/metrics.csv',params={'start':0,'end':now+1}).status_code,403)
        self.assertEqual(customer.put('/api/favorites/'+str(product_id)).status_code,200)
        self.assertEqual(customer.put('/api/favorites/'+str(product_id)).status_code,200)
        self.assertEqual(len(customer.get('/api/favorites').json()),1)
        p['stock']=0
        self.assertEqual(owner.put('/api/owner/products/'+str(product_id),json=p).status_code,200)
        self.assertEqual(public.get('/api/products').json(),[])
        self.assertEqual(customer.get('/api/favorites').json(),[])
        p['stock']=2
        owner.put('/api/owner/products/'+str(product_id),json=p)
        admin.patch('/api/admin/stores/'+str(store_id),json={'status':'suspended','note':'임시 중단'})
        self.assertEqual(public.get('/api/products').json(),[])
        admin.patch('/api/admin/stores/'+str(store_id),json={'status':'approved','note':'재검토 완료'})
        owner.put('/api/owner/store',json=store)
        self.assertEqual(public.get('/api/products').json(),[])
        self.assertEqual(other.delete('/api/owner/products/'+str(product_id)).status_code,404)
        self.assertEqual(owner.delete('/api/owner/products/'+str(product_id)).status_code,200)
        customer.post('/api/logout')
        self.assertEqual(customer.get('/api/me').status_code,401)
        for _ in range(12):
            public.post('/api/login',json={'email':'rate@example.test','password':'bad-password'})
        self.assertEqual(public.post('/api/login',json={'email':'rate@example.test','password':'bad-password'}).status_code,429)


if __name__=='__main__':
    unittest.main()

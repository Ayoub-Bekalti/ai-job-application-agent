import os,tempfile,unittest,json
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import main
from pathlib import Path

class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.patches=[patch.object(main,"DB_PATH",self.tmp.name+"/test.db"),patch.object(main,"TOKEN","testtoken"),patch.object(main,"DATABASE_URL",""),patch.dict(os.environ,{"JOB_SOURCE":"demo","MATCH_MODE":"lexical","GMAIL_ENABLED":"false"})]
        for p in self.patches:p.start()
        self.client=TestClient(main.app)
        self.client.__enter__()
        self.h={"X-App-Token":"testtoken"}
    def tearDown(self):
        self.client.__exit__(None,None,None)
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def get(self,path):return self.client.get(path,headers=self.h)
    def post(self,path,body=None):return self.client.post(path,headers=self.h,json=body)
    def test_auth_and_discovery(self):
        self.assertEqual(self.client.get("/jobs").status_code,401)
        self.assertEqual(self.get("/health").status_code,200)
        a=self.post("/discover").json()["jobs"]
        self.assertEqual(len(a),3); self.assertTrue(all(x["inserted"] for x in a))
        b=self.post("/discover").json()["jobs"]
        self.assertFalse(any(x["inserted"] for x in b))
        jobs=self.get("/jobs").json()
        self.assertEqual(jobs[0]["title"],"Workflow Automation Engineer")
        self.assertEqual(self.get("/metrics").json()["states"]["review"],3)
    def fresh(self):
        id=self.post("/discover").json()["jobs"][0]["id"]
        return id,self.get("/jobs/"+id).json()
    def test_review_and_pdf(self):
        id,j=self.fresh()
        self.assertTrue(self.get(f"/jobs/{id}/cv").content.startswith(b"%PDF"))
        self.assertEqual(self.post(f"/jobs/{id}/send").status_code,403)
        self.assertEqual(self.post(f"/jobs/{id}/review",{"review_hash":"bad","approve":True}).status_code,409)
        self.assertEqual(self.post(f"/jobs/{id}/review",{"review_hash":j["review_hash"],"approve":True}).json()["state"],"approved")
        self.assertEqual(self.post(f"/jobs/{id}/review",{"review_hash":j["review_hash"],"approve":True}).status_code,409)
        with patch.dict(os.environ,{"GMAIL_ENABLED":"true"}),patch.object(main,"gmail_send") as mocked:
            self.assertEqual(self.post(f"/jobs/{id}/send").status_code,403);mocked.assert_not_called()
    def test_non_demo_send_gate_and_uncertainty(self):
        j=json.loads((main.BASE/"data/jobs.json").read_text())[0];j.update(source="manual",recipient="jobs@example.com")
        id=self.post("/jobs",j).json()["id"];detail=self.get("/jobs/"+id).json()
        with patch.dict(os.environ,{"GMAIL_ENABLED":"true"}),patch.object(main,"gmail_send",side_effect=TimeoutError) as mocked:
            self.assertEqual(self.post(f"/jobs/{id}/send").status_code,409)
            self.post(f"/jobs/{id}/review",{"review_hash":detail["review_hash"],"approve":True})
            self.assertEqual(self.post(f"/jobs/{id}/send").status_code,502)
            self.assertEqual(self.post(f"/jobs/{id}/send").status_code,409)
            self.assertEqual(mocked.call_count,1)
            self.assertEqual(self.get(f"/jobs/{id}").json()["state"],"unknown")
    def test_success_and_followups(self):
        j=json.loads((main.BASE/"data/jobs.json").read_text())[0];j.update(source="manual",recipient="jobs@example.com")
        id=self.post("/jobs",j).json()["id"];detail=self.get("/jobs/"+id).json()
        self.post(f"/jobs/{id}/review",{"review_hash":detail["review_hash"],"approve":True})
        with patch.dict(os.environ,{"GMAIL_ENABLED":"true"}),patch.object(main,"gmail_send",return_value="mocked-id"):
            self.assertEqual(self.post(f"/jobs/{id}/send").json()["state"],"sent")
        self.assertEqual(self.get("/followups").json(),[])
        with main.db() as c:main.run(c,"UPDATE jobs SET sent=? WHERE id=?",("2000-01-01T00:00:00+00:00",id))
        self.assertEqual(self.get("/followups").json()[0]["id"],id)
        self.assertEqual(self.post(f"/jobs/{id}/followup-done").json()["state"],"done")
        self.assertEqual(self.get("/followups").json(),[])
        self.assertEqual(self.post(f"/jobs/{id}/outcome",{"state":"interview"}).json()["state"],"interview")
    def test_cross_source_duplicate_and_outcome(self):
        id,j=self.fresh()
        payload=json.loads((main.BASE/"data/jobs.json").read_text())[0]
        payload.update(source="manual",external_id="manual-123",url=payload["url"]+"?utm_source=test#fragment")
        self.assertFalse(self.post("/jobs",payload).json()["inserted"])
        self.assertEqual(self.post(f"/jobs/{id}/outcome",{"state":"interview"}).status_code,409)
    def test_ollama_adapter(self):
        payload=json.loads((main.BASE/"data/jobs.json").read_text())[0]
        response=main.httpx.Response(200,json={"embeddings":[[1,0],[1,0]]})
        with patch.dict(os.environ,{"MATCH_MODE":"ollama"}),patch.object(main,"retry_get_post",return_value=response) as mock:
            score,hits=main.match(payload,main.candidate())
            self.assertGreater(score,60)
            self.assertIn("Python",hits)
            mock.assert_called_once()
    def test_remotive_adapter_and_cooldown(self):
        response=main.httpx.Response(200,json={"jobs":[{"id":123,"title":"QA engineer","company_name":"Example","description":"<p>Python &amp; SQL</p>","url":"https://remotive.com/remote-jobs/test"}]})
        with patch.dict(os.environ,{"JOB_SOURCE":"remotive"}),patch.object(main,"retry_get_post",return_value=response) as mocked:
            first=self.post("/discover").json()
            self.assertEqual(first["source"],"remotive")
            self.assertTrue(first["jobs"][0]["inserted"])
            self.assertEqual(self.post("/discover").json()["skipped"],"provider cooldown")
            mocked.assert_called_once()
    def test_workflow_structure(self):
        for file in (main.BASE/"workflows").glob("*.json"):
            w=json.loads(file.read_text()); names={n["name"] for n in w["nodes"]}
            for name,ports in w["connections"].items():
                self.assertIn(name,names)
                for edge in ports["main"][0]: self.assertIn(edge["node"],names)
            self.assertFalse(w["active"])
if __name__=="__main__":unittest.main()

"""Local browser-test bridge to the real ASGI app with a synthetic model stub.

This process never calls DeepSeek and does not log request or response bodies.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fastapi.testclient import TestClient

from apps.api.app.main import app
from apps.api.app.services import student_extract
from apps.api.app.student_schemas import (
    ExtractedFact,
    QuestionnaireFields,
    ResumeExtraction,
)


def synthetic_model(_prompt, schema, values):
    if schema is ResumeExtraction:
        return ResumeExtraction(facts=[
            ExtractedFact(
                kind="experience",
                label="Synthetic graph retrieval project",
                source={"quote": "Built a synthetic graph database retrieval prototype", "paragraph": 1},
                confidence="high",
            ),
            ExtractedFact(
                kind="course",
                label="Synthetic database course",
                source={"quote": "Synthetic database course", "paragraph": 2},
                confidence="high",
            ),
        ])
    assert schema is QuestionnaireFields
    answers = json.loads(values["answers"])
    return QuestionnaireFields.model_validate({
        "research_questions": [
            {
                "id": question["id"],
                "question": question["text"],
                "explanation": question["detail"],
            }
            for question in answers["ordered_questions"]
        ],
        "contact_purpose": answers["contact_purpose"],
    })


student_extract._invoke_structured = synthetic_model
request_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.forward()

    def do_POST(self):
        self.forward()

    def do_PATCH(self):
        self.forward()

    def do_PUT(self):
        self.forward()

    def do_DELETE(self):
        self.forward()

    def log_message(self, _format, *_args):
        pass

    def forward(self):
        content_length = int(self.headers.get("content-length", "0"))
        if content_length > 8 * 1024 * 1024:
            self.send_error(413)
            return
        body = self.rfile.read(content_length)
        headers = {
            key: value
            for key, value in self.headers.items()
            if key.lower() not in {"host", "connection", "content-length", "accept-encoding"}
        }
        with request_lock:
            client.cookies.clear()
            response = client.request(
                self.command,
                self.path,
                content=body,
                headers=headers,
                follow_redirects=False,
            )
        self.send_response(response.status_code)
        for key, value in response.headers.multi_items():
            if key.lower() not in {"content-length", "transfer-encoding", "connection"}:
                self.send_header(key, value)
        self.send_header("content-length", str(len(response.content)))
        self.end_headers()
        self.wfile.write(response.content)


if __name__ == "__main__":
    with TestClient(app) as client:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        print(server.server_address[1], flush=True)
        try:
            server.serve_forever()
        finally:
            server.server_close()

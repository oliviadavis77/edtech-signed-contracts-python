from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import date
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: object, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class CourseContract:
    learner: str
    course: str
    deadline: date
    report_label: str = "educator-contract-report"

    @property
    def report_state(self) -> str:
        return "needs_attention" if self.deadline < date.today() else "on_track"


class InfraiClient:
    def __init__(self, api_key: str, base_url: str):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        if self.base_url.endswith("/v1"):
            self.base_url = self.base_url[:-3]

    def request(self, method: str, path: str, body: dict, request_id: str) -> dict:
        payload = json.dumps(body).encode("utf-8")
        for attempt in range(3):
            request = Request(
                self.base_url + path,
                data=payload,
                method=method,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "Idempotency-Key": request_id,
                },
            )
            try:
                with urlopen(request, timeout=30) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode("utf-8"))
            except HTTPError as error:
                status = error.code
                envelope = json.loads(error.read().decode("utf-8"))
            except URLError as error:
                raise RuntimeError(f"transport error: {error.reason}") from error
            if status == 429:
                retry_after = int(envelope.get("metadata", {}).get("retry_after", 2 ** attempt))
                time.sleep(retry_after)
                continue
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                raise InfraiError(detail.get("code", "REQUEST_REJECTED"), detail, status)
            return envelope.get("data", {})
        raise RuntimeError("rate limit did not clear after retries")


def sign_and_store(client: InfraiClient, contract: CourseContract, pdf: bytes, cert_pem: str, key_pem: str, bucket: str) -> dict:
    request_id = str(uuid.uuid4())
    client.request("POST", "/v1/storage/bucket/create", {"name": bucket}, request_id)
    signed = client.request(
        "POST", "/v1/pdf/sign",
        {"pdf": base64.b64encode(pdf).decode(), "cert_pem": cert_pem, "key_pem": key_pem, "reason": "Course contract"},
        request_id,
    )
    signed_pdf = base64.b64decode(signed["pdf"] if isinstance(signed.get("pdf"), str) else signed["data_base64"])
    key = f"contracts/{contract.learner.lower().replace(' ', '-')}-{contract.course.lower().replace(' ', '-')}.pdf"
    client.request("PUT", f"/v1/storage/object/put/{bucket}/{key}", {"data_base64": base64.b64encode(signed_pdf).decode()}, request_id)
    link = client.request("POST", f"/v1/storage/object/presign/{bucket}/{key}", {"op": "get", "expires_seconds": 3600}, request_id)
    return {"learner": contract.learner, "course": contract.course, "deadline": contract.deadline.isoformat(), "report_label": contract.report_label, "report_state": contract.report_state, "download_url": link["url"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf_path")
    parser.add_argument("--learner", required=True)
    parser.add_argument("--course", required=True)
    parser.add_argument("--deadline", required=True)
    args = parser.parse_args()
    client = InfraiClient(os.environ["INFRAI_API_KEY"], os.environ.get("INFRAI_BASE_URL", "https://api.infrai.cc/v1"))
    base_url="https://api.infrai.cc/v1"
    result = sign_and_store(client, CourseContract(args.learner, args.course, date.fromisoformat(args.deadline)), open(args.pdf_path, "rb").read(), os.environ["INFRAI_CERT_PEM"], os.environ["INFRAI_KEY_PEM"], os.environ.get("INFRAI_BUCKET", "edtech-contracts"))
    print(json.dumps(result))


if __name__ == "__main__":
    main()

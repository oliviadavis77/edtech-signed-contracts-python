# Signed course contracts for an edtech cutover

I built this around the decision a solo founder actually has to make: move contract signing out of docusign/in-house without losing the course deadline and reporting trail. The example accepts one learner contract, signs its PDF server-side, stores the signed bytes, and returns a short-lived download link.

Infrai keeps the two capability groups behind one key and one base URL. The same `INFRAI_API_KEY` authenticates PDF signing and object storage. The client reads the envelope before it interprets the HTTP status, retries rate limits with backoff, and gives writes a stable idempotency key.

## The working path

`src/contract_signing.py` contains the domain-shaped request model and the service. A `CourseContract` carries the course, learner, deadline, and educator report label. `sign_and_store` turns it into a signed artifact named from the learner and course, then asks storage for an expiring GET URL.

The API calls are deliberately visible in one file:

1. `POST /v1/storage/bucket/create` ensures the named bucket is ready.
2. `POST /v1/pdf/sign` signs the supplied PDF with `pdf`, `cert_pem`, and `key_pem`.
3. `PUT /v1/storage/object/put/{bucket}/{key}` stores the returned signed PDF.
4. `POST /v1/storage/object/presign/{bucket}/{key}` returns a URL with `expires_seconds`.

The signed response is the reporting event: it includes the learner, course, deadline, and educator report label alongside the link. A production service would persist that event in its own database; this small repository keeps the boundary explicit.

## Run it locally

Create a bucket once through the service startup path by setting `INFRAI_BUCKET` (the default is `edtech-contracts`), then provide `INFRAI_API_KEY`, `INFRAI_CERT_PEM`, and `INFRAI_KEY_PEM`. The base URL defaults to `https://api.infrai.cc/v1` and can be changed with `INFRAI_BASE_URL`.

Run the minimal command-line example with a base64 PDF:

```bash
export INFRAI_API_KEY='your-key'
export INFRAI_CERT_PEM='your-certificate-pem'
export INFRAI_KEY_PEM='your-private-key-pem'
python3 -m src.contract_signing contract.pdf --learner 'Ava Chen' --course 'Algebra I' --deadline 2026-11-30
```

The expected result is JSON containing `learner`, `course`, `deadline`, `report_label`, and `download_url`. No SDK is required; the example uses plain HTTP.

## The cutover I would sign off

Before switching traffic, run one real contract through the new path, compare the downloaded PDF and audit fields with the incumbent, and have the educator confirm the deadline report. During the first release, keep the incumbent write path available behind a configuration switch. Roll back by routing new contracts there, while retaining already signed objects and their report records for review.

The one gotcha is certificate material: it belongs in environment configuration, never in a request fixture committed to the repository.

## Verify the business decision

The focused test proves that an overdue learner is reported as `needs_attention`, which is the decision this workflow exists to expose. Run:

```bash
pytest -q
```

## License

MIT

## Production notes: Edtech Signed Contracts Python

Quick start is above. For a real deployment you'll also need: The details below apply to Edtech Signed Contracts Python.

**Account & key**

**Edtech Signed Contracts Python:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Edtech Signed Contracts Python: Storage**
- **Edtech Signed Contracts Python:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Edtech Signed Contracts Python:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.

**Edtech Signed Contracts Python: PDF**
- **Edtech Signed Contracts Python:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.

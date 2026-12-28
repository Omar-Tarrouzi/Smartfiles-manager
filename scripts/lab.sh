#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
model=${1:-instance/ranking/reranker.json}
test -s "$model"
docker build -f ranking_service/Dockerfile -t smartfiles-ranking:lab .
kind create cluster --name smartfiles --wait 120s
kind load docker-image smartfiles-ranking:lab --name smartfiles
keyfile=$(mktemp)
trap 'rm -f "$keyfile"' EXIT
openssl rand -hex 32 | tr -d '\n' > "$keyfile"
kubectl --context kind-smartfiles create secret generic smartfiles-lab --from-file="key=$keyfile" --from-file="model.json=$model"
terraform -chdir=infra init -input=false
terraform -chdir=infra validate
terraform -chdir=infra apply -input=false -auto-approve
kubectl --context kind-smartfiles rollout status deployment/smartfiles-ranking --timeout=120s
kubectl --context kind-smartfiles exec -i deployment/smartfiles-ranking -- .venv/bin/python - <<'PY'
import json, os, urllib.request
row = dict(semantic=0.75, name_overlap=0.0, description_overlap=1.0, tag_overlap=0.5)
payload = dict(embedding="qwen3-embedding:0.6b", candidates=[row])
def post(path, data):
    req = urllib.request.Request("http://ranking:8010/"+path, data=json.dumps(data).encode(),
        headers={"Content-Type":"application/json","X-API-Key":os.environ["SMARTFILES_RANKING_KEY"]})
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.load(response)
result=post("rank",payload)
assert 0 <= result["scores"][0] <= 1
assert post("feedback",dict(request_id=result["request_id"],position=0,relevant=True))["saved"]
print("Ranking and feedback OK")
PY

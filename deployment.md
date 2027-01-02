# Quick Start: Spin Up from Scratch

### 0. Set Environment Variables
```bash
export RG="rg-agentic-aks-lab"
export LOCATION="centralindia"
export ACR_NAME="acragenticlab29657"     # Change if recreating with a new unique name
export AKS_NAME="aks-agentic-lab"
export AMR_NAME="amr-agentic-lab-$RANDOM"
export NS="agentic-app"
```

### 1. Create Resource Group, ACR & AKS
```bash
az group create --name "$RG" --location "$LOCATION"

az acr create \
  --resource-group "$RG" \
  --name "$ACR_NAME" \
  --sku Basic

az aks create \
  --resource-group "$RG" \
  --name "$AKS_NAME" \
  --node-count 1 \
  --node-vm-size Standard_B2s_v2 \
  --attach-acr "$ACR_NAME" \
  --generate-ssh-keys

az aks get-credentials --resource-group "$RG" --name "$AKS_NAME" --overwrite-existing
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
```

### 2. Provision Azure Managed Redis (TLS Port 10000)
```bash
az provider register --namespace Microsoft.Cache
az extension add --name redisenterprise --upgrade

az redisenterprise create \
  --resource-group "$RG" \
  --cluster-name "$AMR_NAME" \
  --location "$LOCATION" \
  --sku MemoryOptimized_M10 \
  --high-availability Disabled \
  --access-keys-auth Enabled \
  --public-network-access Enabled \
  --clustering-policy EnterpriseCluster
```

### 3. Inject Redis Credentials into AKS (`azure-redis-secret`)
```bash
export AMR_HOST=$(az redisenterprise show --resource-group "$RG" --cluster-name "$AMR_NAME" --query hostName -o tsv)
export AMR_KEY=$(az redisenterprise database list-keys --resource-group "$RG" --cluster-name "$AMR_NAME" --query primaryKey -o tsv)

kubectl create secret generic azure-redis-secret \
  --namespace "$NS" \
  --from-literal=REDIS_HOST="$AMR_HOST" \
  --from-literal=REDIS_PORT="10000" \
  --from-literal=REDIS_PASSWORD="$AMR_KEY" \
  --from-literal=REDIS_SSL="true" \
  --dry-run=client -o yaml | kubectl apply -f -
```

### 4. Build Image & Deploy to AKS
```bash
az acr build --registry "$ACR_NAME" --image agentic-aks-lab:latest .

# Apply all manifests (vLLM server, services, agentic-api)
kubectl apply -f k8s/
kubectl rollout status deployment/agentic-api -n "$NS"
```

### 5. Get Your Public Endpoint
```bash
export EXTERNAL_IP=$(kubectl get svc agentic-api-service -n "$NS" -o jsonpath='{.status.loadBalancer.ingress[0].ip}')
echo "App URL: http://$EXTERNAL_IP/"
```

---

## Seed Customer Data
```bash
python3 -c '
import os, redis

r = redis.Redis(
    host=os.environ["AMR_HOST"],
    port=10000,
    password=os.environ["AMR_KEY"],
    ssl=True,
    decode_responses=True,
)
pipe = r.pipeline(transaction=False)
pipe.hset("customer:CUST-101", mapping={
    "name": "Gursimran",
    "tier": "Gold",
    "last_order": "ORD-9042",
    "order_status": "Delivered yesterday",
})
pipe.hset("customer:CUST-102", mapping={
    "name": "Priya",
    "tier": "Silver",
    "last_order": "ORD-9105",
    "order_status": "In transit",
})
pipe.execute()
print("Ping:", r.ping(), "| Customers:", r.keys("customer:*"))
'
```

---

## Verification & Testing

### 1. Open the Web UI
Navigate to `http://<EXTERNAL_IP>/`, open the **Settings** gear icon, disable **Demo Mode**, enter `http://<EXTERNAL_IP>`, and click **Check health →**.

### 2. Smoke Test via `curl`
```bash
curl -s -X POST "http://$EXTERNAL_IP/ask" \
  -H "Content-Type: application/json" \
  -d '{"query": "Hi, can you check my last order?", "customer_id": "CUST-101", "thread_id": "smoke-1"}'
```

### 3. Run Security & Parallel Load Tests
Update `BASE_URL` in `tests/test_security_and_load.py` if your IP changed, then run:
```bash
ruff check .
python3 tests/test_security_and_load.py
```

---

## Common Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Connection closed by server` | Missing `REDIS_SSL=true` or `REDIS_PASSWORD` | Verify `envFrom` references `azure-redis-secret` in `k8s/deployment.yaml` and `app/agent.py` passes `ssl=REDIS_SSL, password=REDIS_PASSWORD`. |
| `ClusterCrossSlotError` | `r.pipeline()` used without `transaction=False` | Use `r.pipeline(transaction=False)` for multi-key batches. |
| `FileResponse` error on `/` | `static/` not copied into Docker image | Ensure `COPY static/ ./static/` is in `Dockerfile` and rebuild via `az acr build`. |
| `HTTP 422` on `/ask` | Invalid `customer_id` / `thread_id` or `query` > 1000 chars | Expected security validation—use alphanumeric IDs (`A-Za-z0-9_-`). |

---

## Tear Down (Stop All Costs)

### Delete Everything ($0/day)
```bash
az group delete --name rg-agentic-aks-lab --yes --no-wait
```

Verify removal after ~2 minutes:
```bash
az group show --name rg-agentic-aks-lab
```
*(Should return `ResourceGroupNotFound`.)*

### Pause Compute Only (Delete Redis, Stop AKS)
```bash
az redisenterprise delete --resource-group rg-agentic-aks-lab --cluster-name "$AMR_NAME" --yes
az aks stop --resource-group rg-agentic-aks-lab --name aks-agentic-lab
```
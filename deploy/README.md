# Docker and Kubernetes

**Not verified yet:** these files were written and checked for structure on a computer without Docker or
Kubernetes. They have not been run. The application itself does not need them.

## Docker Compose

    docker compose up --build

## Kubernetes (kind)

    kind create cluster --name copilot
    docker build -f deploy/docker/api.Dockerfile -t northwind/copilot-api:local .
    docker build -f deploy/docker/frontend.Dockerfile -t northwind/copilot-frontend:local .
    kind load docker-image northwind/copilot-api:local northwind/copilot-frontend:local --name copilot
    kubectl apply -f deploy/k8s/
    kubectl -n copilot get pods -w
    kubectl -n copilot port-forward service/frontend 3000:80

Replace the placeholder values in `01-config.yaml` first.

## Evidence for D6

    kubectl -n copilot get pods                                     # all pods Running and 1/1
    kubectl -n copilot scale deployment/vectorstore --replicas=0
    kubectl -n copilot get pods                                     # the api pod becomes 0/1 within about 20 seconds
    kubectl -n copilot scale deployment/vectorstore --replicas=1    # and returns to 1/1
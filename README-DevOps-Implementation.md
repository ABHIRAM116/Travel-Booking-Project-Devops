# Wanderlust Travel Booking Application

A Flask-based travel booking application with a practical DevOps
implementation covering containerization, CI, Kubernetes deployment,
GitOps, and monitoring.

**Repository:**
[Travel-Booking-Project-Devops](https://github.com/ABHIRAM116/Travel-Booking-Project-Devops)\
**Container image:**
[abhiram1188/wanderlust](https://hub.docker.com/r/abhiram1188/wanderlust)

------------------------------------------------------------------------

## Project at a Glance

  Area               Implementation
  ------------------ ----------------------------------------------
  Application        Flask, Python, HTML, CSS, JavaScript
  Database           SQLite
  Containerization   Docker multi-stage build, Distroless runtime
  CI                 GitHub Actions
  Image registry     Docker Hub
  Orchestration      Kubernetes
  Packaging          Helm
  GitOps             Argo CD
  Monitoring         Prometheus and Grafana

## Repository Layout

``` text
.
├── .github/workflows/ci.yaml    # CI pipeline
├── argocd/application.yaml      # Argo CD application
├── backend/                     # Flask app, database and tests
├── frontend/                    # Web interface
├── helm/wanderlust/              # Helm chart and ServiceMonitor
├── k8s/manifests/                # Kubernetes manifests
├── Dockerfile                    # Multi-stage container build
├── compose.yaml                  # Local container setup
└── requirements.txt              # Python dependencies
```

# 1. Application Implementation

This section covers the application before the DevOps workflow is
applied.

## 1.1 Clone the repository

``` bash
git clone https://github.com/ABHIRAM116/Travel-Booking-Project-Devops.git
cd Travel-Booking-Project-Devops
```

## 1.2 Set up the Python environment

``` bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 1.3 Run the application

``` bash
python backend/app.py
```

Open the local address printed by the application.

## 1.4 Run the unit tests

``` bash
python -m unittest discover -s backend/tests -v
```

## 1.5 Application functionality

-   Browse and filter travel destinations.
-   Search for flights and hotels.
-   Create and cancel bookings.
-   Check application health through `/api/health`.
-   Store booking data in SQLite.

# 2. DevOps Implementation

The following steps describe how the application is containerized,
tested, published, deployed, and monitored.

## 2.1 Version control --- Git and GitHub

The source code and deployment configuration are maintained in GitHub.
Push changes to `main` to trigger the CI workflow.

``` bash
git status
git add .
git commit -m "Describe the change"
git push origin main
```

## 2.2 Containerization --- Docker

The Dockerfile uses a multi-stage build. Dependencies are installed in a
Python 3.13 slim builder stage, and the application runs in a Distroless
Python runtime as a non-root user. Gunicorn serves the application on
port `5000`.

**Build the image**

``` bash
docker build -t wanderlust:local .
```

**Run the container**

``` bash
docker run -d \
  --name wanderlust-app \
  -p 5001:5000 \
  -v wanderlust-data:/app/data \
  wanderlust:local
```

**Verify the container and health endpoint**

``` bash
docker ps
docker logs wanderlust-app
curl http://localhost:5001/api/health
```

**Stop and remove the container**

``` bash
docker stop wanderlust-app
docker rm wanderlust-app
```

The named volume stores SQLite data separately from the container.

## 2.3 Local orchestration --- Docker Compose

The Compose configuration builds the application image, maps host port
`5001` to container port `5000`, and mounts the `wanderlust-data` named
volume.

**Start the application**

``` bash
docker compose up --build -d
```

**Check status and logs**

``` bash
docker compose ps
docker compose logs -f wanderlust
```

**Stop the application**

``` bash
docker compose down
```

The named volume is retained by default. Do not add `-v` unless you
intend to remove the database volume.

## 2.4 Continuous integration and image publishing --- GitHub Actions

**Workflow:** `.github/workflows/ci.yaml`

The workflow runs on pushes to the `main` branch. It:

1.  Checks out the repository.
2.  Sets up Python 3.13 and installs dependencies.
3.  Runs backend unit tests.
4.  Builds the Docker image using Docker Buildx.
5.  Pushes the image to Docker Hub using the Git commit SHA as the tag.
6.  Updates the image tag in `helm/wanderlust/values.yaml`.
7.  Commits and pushes the Helm update to GitHub.

**Configure repository secrets**

In GitHub, open **Settings → Secrets and variables → Actions** and add:

  Secret                 Value
  ---------------------- -------------------------
  `DOCKERHUB_USERNAME`   Docker Hub username
  `DOCKERHUB_TOKEN`      Docker Hub access token

The image is published to `abhiram1188/wanderlust`.

To verify the pipeline, open the repository's **Actions** tab and
inspect the latest **Wanderlust CI Pipeline** run.

## 2.5 Kubernetes deployment with Helm

The Helm chart is located at `helm/wanderlust/`. It defines the
application Deployment, Service, Ingress, PersistentVolumeClaim, and
ServiceMonitor.

**Check the cluster**

``` bash
kubectl get nodes
kubectl get storageclass
```

**Validate and render the Helm chart**

``` bash
helm lint helm/wanderlust
helm template wanderlust helm/wanderlust
```

**Install or upgrade the application**

``` bash
helm upgrade --install wanderlust ./helm/wanderlust \
  --namespace default
```

**Verify deployed resources**

``` bash
kubectl get deployments,pods,services,pvc -n default
```

The application listens on container port `5000`. The Service exposes
port `80` and NodePort `30080`. The Ingress hostname is `travel.local`.

> **Storage consideration:** The application uses SQLite on persistent
> storage. Keep one application replica with the current design. A
> shared database architecture is needed before scaling the application
> to multiple replicas.

## 2.6 GitOps deployment --- Argo CD

**Application manifest:** `argocd/application.yaml`

The Argo CD Application tracks the repository's `main` branch and
deploys the Helm chart from `helm/wanderlust` into the Kubernetes
`default` namespace.

**Create or update the Argo CD Application**

``` bash
kubectl apply -f argocd/application.yaml
```

**Check the Application**

``` bash
kubectl get applications -n argocd
```

The current configuration uses manual synchronization. If the Argo CD
CLI is installed and authenticated, check and sync the application:

``` bash
argocd app get wanderlust
argocd app sync wanderlust
```

After CI updates the Helm image tag, Argo CD detects the Git change.
Synchronize the application to apply the updated configuration to
Kubernetes.

## 2.7 Monitoring --- Prometheus and Grafana

The Flask application exposes metrics through `/metrics`. The Helm chart
includes a ServiceMonitor that selects the Wanderlust Service and
configures Prometheus to scrape the metrics endpoint.

**Check monitoring components**

``` bash
kubectl get pods -n monitoring
kubectl get services -n monitoring
kubectl get servicemonitor -n default
```

**Access Prometheus**

Run the port-forward command:

``` bash
kubectl port-forward svc/monitoring-kube-prometheus-prometheus \
  9090:9090 -n monitoring
```

Open `http://localhost:9090` and check **Status → Targets** to confirm
that the Wanderlust target is up.

**Access Grafana**

Open a second terminal and run:

``` bash
kubectl port-forward svc/monitoring-grafana \
  3000:80 -n monitoring
```

Open `http://localhost:3000`. Retrieve the Grafana admin password from
the Kubernetes Secret in your cluster. Do not store credentials in Git.

**Application metrics**

  Metric                            Purpose
  --------------------------------- ------------------------------------
  `http_requests_total`             Total HTTP requests
  `http_request_duration_seconds`   HTTP request duration
  `http_requests_in_progress`       Requests currently being processed

**Example PromQL queries**

Total HTTP requests:

``` promql
sum(http_requests_total)
```

HTTP request rate over five minutes:

``` promql
sum(rate(http_requests_total[5m]))
```

HTTP 5xx error rate:

``` promql
sum(rate(http_requests_total{status=~"5.."}[5m])) or vector(0)
```

P95 response latency:

``` promql
histogram_quantile(
  0.95,
  sum by (le) (rate(http_request_duration_seconds_bucket[5m]))
)
```

The Grafana dashboards cover infrastructure and application performance,
including CPU, memory, pod health, container restarts, request rate,
error rate, latency, and endpoint activity.

**Configured application alerts**

-   Wanderlust Application Unavailable
-   Wanderlust High HTTP Error Rate
-   Wanderlust High Response Latency

## 2.8 End-to-end delivery flow

1.  Commit and push a change to `main`.
2.  GitHub Actions installs dependencies and runs unit tests.
3.  If tests pass, the workflow builds and pushes a SHA-tagged Docker
    image.
4.  The workflow updates the image tag in Helm values and pushes the
    GitOps commit.
5.  Argo CD detects the change. With the current manual sync
    configuration, synchronize the application.
6.  Kubernetes deploys the image version specified in Helm.
7.  Prometheus scrapes application metrics and Grafana displays
    dashboards and alerts.

------------------------------------------------------------------------

## Operational Notes

-   A working Kubernetes cluster is required for deployment.
-   A suitable StorageClass or persistent-volume provisioner is required
    for the database PVC.
-   An Ingress controller is required for the `travel.local` Ingress
    route.
-   SQLite is not configured for multi-replica use.
-   Argo CD synchronization is manual in the current configuration.
-   Never commit registry tokens, passwords, or other credentials.

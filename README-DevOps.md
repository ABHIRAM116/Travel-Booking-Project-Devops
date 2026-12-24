# Wanderlust Travel Booking Application

A containerized, three-tier travel booking application with an
end-to-end DevOps workflow using GitHub Actions, Docker, Kubernetes,
Helm, Argo CD, Prometheus, and Grafana.

## Overview

Wanderlust is a travel booking web application that allows users to
explore destinations, search flights and hotels, make bookings, and
cancel reservations.

This project demonstrates application containerization, automated
testing and image publishing, Kubernetes deployment with Helm,
GitOps-based deployment management, and application and infrastructure
monitoring.

## Architecture

``` mermaid
flowchart TD
    A[Developer] --> B[GitHub Repository]
    B --> C[GitHub Actions CI Pipeline]
    C --> D[Install Dependencies and Run Unit Tests]
    D --> E[Build Docker Image]
    E --> F[Push Image to Docker Hub]
    F --> G[Update Helm Image Tag]
    G --> H[GitOps Commit to GitHub]
    H --> I[Argo CD]
    I --> J[Kubernetes Cluster]
    J --> K[Wanderlust Application]
    K --> L[/metrics endpoint]
    L --> M[Prometheus]
    M --> N[Grafana Dashboards and Alerts]
```

## Technology Stack

  Technology              Purpose
  ----------------------- ----------------------------------
  Python and Flask        Backend application
  HTML, CSS, JavaScript   Frontend
  SQLite                  Application database
  Git and GitHub          Source code management
  GitHub Actions          CI pipeline automation
  Docker                  Application containerization
  Docker Hub              Container image registry
  Kubernetes              Container orchestration
  Helm                    Kubernetes package management
  Argo CD                 GitOps deployment management
  Prometheus              Metrics collection
  Grafana                 Monitoring dashboards and alerts
  Gunicorn                Python application server

## Application Features

-   Browse and filter travel destinations.
-   Search available flights and hotels.
-   Create flight and hotel bookings.
-   Cancel bookings.
-   Validate API requests.
-   Check application health through `/api/health`.
-   Expose application metrics through `/metrics`.

## DevOps Implementation

### 1. Containerization with Docker

The application uses a multi-stage Docker build.

-   Python 3.13 slim is used as the builder image.
-   Dependencies are installed in a virtual environment.
-   The runtime uses a Distroless Python image.
-   The application runs as a non-root user.
-   Application port: `5000`.
-   A container health check calls `/api/health`.
-   SQLite data is stored under `/app/data`.

Build and run:

``` bash
docker build -t wanderlust:local .
docker run -d --name wanderlust-app -p 5001:5000 wanderlust:local
```

Open `http://localhost:5001`.

Run with Docker Compose:

``` bash
docker compose up --build -d
```

Stop the application:

``` bash
docker compose down
```

Docker Compose uses the named volume `wanderlust-data` for persistent
database storage.

### 2. CI Pipeline with GitHub Actions

Workflow: `.github/workflows/ci.yaml`

The pipeline runs on pushes to the `main` branch.

Pipeline stages:

1.  Check out the source code.
2.  Set up Python 3.13.
3.  Install dependencies.
4.  Run unit tests using Python unittest.
5.  Set up Docker Buildx.
6.  Log in to Docker Hub.
7.  Build and push the Docker image.
8.  Update the image tag in Helm values.
9.  Commit and push the Helm configuration update.

Images are tagged with the Git commit SHA:

`abhiram1188/wanderlust:<commit-sha>`

Configure these GitHub repository secrets:

-   `DOCKERHUB_USERNAME`
-   `DOCKERHUB_TOKEN`

### 3. Kubernetes Deployment

The application is deployed to Kubernetes using the Helm chart.

Resources include:

-   Deployment: manages application pods.
-   Service: exposes the application inside the cluster.
-   PersistentVolumeClaim: provides persistent storage for SQLite.
-   Ingress: defines application routing.

  Setting            Value
  ------------------ -----------------------
  Application port   5000
  Service port       80
  NodePort           30080
  Ingress hostname   `travel.local`
  Database           SQLite
  Database path      `/app/data/travel.db`

The application is designed for a single replica because SQLite is not
configured as a shared multi-replica database.

### 4. Helm

Chart location: `helm/wanderlust/`

-   `Chart.yaml` - chart metadata.
-   `values.yaml` - configurable deployment values.
-   `templates/deployment.yaml` - application Deployment.
-   `templates/service.yaml` - Kubernetes Service.
-   `templates/ingress.yaml` - Ingress configuration.
-   `templates/pvc.yaml` - persistent storage.
-   `templates/servicemonitor.yaml` - Prometheus monitoring
    configuration.

### 5. GitOps with Argo CD

Application configuration: `argocd/application.yaml`

Argo CD monitors the GitHub repository's `main` branch and uses the Helm
chart at `helm/wanderlust`.

After the CI pipeline publishes an image, it updates the Helm image tag
in Git. Argo CD can then synchronize the updated configuration with the
Kubernetes cluster.

The current Argo CD configuration uses manual synchronization.

### 6. Monitoring with Prometheus and Grafana

Prometheus and Grafana are installed in the Kubernetes `monitoring`
namespace.

The Flask application exposes metrics through `/metrics`.

Custom application metrics:

-   `http_requests_total` - total HTTP requests.
-   `http_request_duration_seconds` - HTTP request duration.
-   `http_requests_in_progress` - requests currently being processed.

A ServiceMonitor in the Helm chart configures Prometheus to discover and
scrape application metrics.

**Infrastructure monitoring**

-   Node CPU and memory usage.
-   Pod status and resource usage.
-   Container restarts.
-   Network traffic.
-   Application available and desired replicas.

**Application monitoring**

-   Total HTTP requests.
-   HTTP request rate.
-   HTTP 5xx error rate.
-   P95 response latency.
-   Requests by endpoint.

**Configured alert rules**

-   Wanderlust Application Unavailable.
-   Wanderlust High HTTP Error Rate.
-   Wanderlust High Response Latency.

## Running Unit Tests

Install dependencies:

``` bash
pip install -r requirements.txt
```

Run tests:

``` bash
python -m unittest discover -s backend/tests -v
```

## Repository Structure

``` text
Travel-Booking-Project-Devops/
├── .github/workflows/ci.yaml
├── argocd/application.yaml
├── backend/
│   ├── app.py
│   ├── db.py
│   ├── services.py
│   └── tests/
├── frontend/
│   ├── app.js
│   ├── index.html
│   └── styles.css
├── helm/wanderlust/
│   ├── Chart.yaml
│   ├── values.yaml
│   └── templates/
├── k8s/manifests/
├── Dockerfile
├── compose.yaml
├── requirements.txt
└── README.md
```

## Limitations and Future Improvements

-   SQLite is used for the application database; a production deployment
    could use a managed relational database.
-   The current application is configured for a single replica because
    of its SQLite storage design.
-   Authentication and payment gateway integration are outside the
    current project scope.
-   Automated Argo CD synchronization can be enabled as a future
    improvement.
-   Security scanning and infrastructure-as-code automation can be added
    in future iterations.

## Author

**Abhiram**

-   GitHub: [ABHIRAM116](https://github.com/ABHIRAM116)
-   Docker Hub: [abhiram1188](https://hub.docker.com/u/abhiram1188)

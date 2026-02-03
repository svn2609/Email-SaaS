# Phase 1: AWS Infrastructure Setup

# Step 1: Create EKS cluster with eksctl
eksctl create cluster \
  --name email-saas-cluster \
  --region us-east-1 \
  --nodegroup-name standard-workers \
  --node-type t3.medium \
  --nodes 3 \
  --nodes-min 2 \
  --nodes-max 4 \
  --managed

# Recommended EC2 Instance Type: t3.medium or t3.large
# 1. t3.medium: 2 vCPU, 4 GB RAM (~$0.0416/hour)
# 2. t3.large: 2 vCPU, 8 GB RAM (~$0.0832/hour)

# Step 2: Configure kubectl
# Update kubeconfig
aws eks update-kubeconfig --region us-east-1 --name email-saas-cluster

# Verify cluster connection
kubectl get nodes

# Phase 2: Container Registry Setup

# Authenticate Docker to ECR
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <your-account-id>.dkr.ecr.us-east-1.amazonaws.com

# Create ECR repositories for each service
aws ecr create-repository --repository-name email-saas/clerk --region us-east-1
aws ecr create-repository --repository-name email-saas/aurinko --region us-east-1
aws ecr create-repository --repository-name email-saas/mails --region us-east-1
aws ecr create-repository --repository-name email-saas/rag --region us-east-1
aws ecr create-repository --repository-name email-saas/orama --region us-east-1

# Phase 3: Build and Push Docker Images

# Step 4: Create Missing Dockerfiles
# Written separately for each microservice

# Step 5: Build and Push Images
# Set your AWS account ID
export AWS_ACCOUNT_ID=<your-account-id>
export AWS_REGION=us-east-1

# Build and push CLERK service
docker build -f Dockerfile.clerk -t email-saas/clerk:latest .
docker tag email-saas/clerk:latest $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/clerk:latest
docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/clerk:latest

# Build and push AURINKO service
docker build -f Dockerfile.aurinko -t email-saas/aurinko:latest .
docker tag email-saas/aurinko:latest $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/aurinko:latest
docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/aurinko:latest

# Build and push MAILS service
docker build -f Dockerfile.mail -t email-saas/mails:latest .
docker tag email-saas/mails:latest $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/mails:latest
docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/mails:latest

# Build and push RAG service
docker build -f Dockerfile.rag -t email-saas/rag:latest .
docker tag email-saas/rag:latest $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/rag:latest
docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/rag:latest

# Build and push ORAMA service
docker build -f Dockerfile.orama -t email-saas/orama:latest .
docker tag email-saas/orama:latest $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/orama:latest
docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/email-saas/orama:latest

# Phase 4: Kubernetes Configuration

# Step 6: Create Kubernetes Secrets
# Created a file k8s-secrets.yaml

# Apply secrets:
kubectl apply -f k8s-secrets.yaml

# Step 7: Create Kubernetes Deployments and Services
# Created k8s-deployments.yaml
# To replace <AWS_ACCOUNT_ID> with actual AWS account ID, then apply:
kubectl apply -f k8s-deployments.yaml

# Phase 5: Ingress Setup (Optional but Recommended)

# Step 8: Install AWS Load Balancer Controller
# Install AWS Load Balancer Controller
helm repo add eks https://aws.github.io/eks-charts
helm repo update

kubectl apply -k "github.com/aws/eks-charts/stable/aws-load-balancer-controller/crds?ref=master"

helm install aws-load-balancer-controller eks/aws-load-balancer-controller \
  -n kube-system \
  --set clusterName=email-saas-cluster \
  --set serviceAccount.create=false \
  --set serviceAccount.name=aws-load-balancer-controller

# Step 9: Create Ingress
# Create k8s-ingress.yaml
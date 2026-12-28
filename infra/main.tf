terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.36"
    }
  }
}

provider "kubernetes" {
  config_path    = pathexpand("~/.kube/config")
  config_context = "kind-smartfiles"
}

resource "kubernetes_deployment_v1" "ranking" {
  metadata {
    name = "smartfiles-ranking"
  }
  spec {
    replicas = 1
    selector {
      match_labels = { app = "smartfiles-ranking" }
    }
    template {
      metadata {
        labels = { app = "smartfiles-ranking" }
      }
      spec {
        container {
          name              = "ranking"
          image             = "smartfiles-ranking:lab"
          image_pull_policy = "Never"
          port {
            container_port = 8010
          }
          env {
            name = "SMARTFILES_RANKING_KEY"
            value_from {
              secret_key_ref {
                name = "smartfiles-lab"
                key  = "key"
              }
            }
          }
          volume_mount {
            name       = "model"
            mount_path = "/model.json"
            sub_path   = "model.json"
            read_only  = true
          }
          readiness_probe {
            http_get {
              path = "/health"
              port = 8010
            }
            period_seconds = 5
          }
        }
        volume {
          name = "model"
          secret {
            secret_name = "smartfiles-lab"
          }
        }
      }
    }
  }
}

resource "kubernetes_service_v1" "ranking" {
  metadata {
    name = "ranking"
  }
  spec {
    selector = { app = "smartfiles-ranking" }
    port {
      port        = 8010
      target_port = 8010
    }
  }
}

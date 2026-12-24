variable "project_id" {
  description = "The GCP Project ID"
  type        = string
}

variable "region" {
  description = "The GCP region for services"
  type        = string
  default     = "us-central1"
}

variable "app_name" {
  description = "Base name for all resources"
  type        = string
  default     = "enterprise-rag"
}

variable "qdrant_url" {
  description = "Qdrant Cloud endpoint"
  type        = string
}

variable "qdrant_api_key" {
  description = "Qdrant Cloud API Key"
  type        = string
  sensitive   = true
}

variable "db_password" {
  description = "Postgres Password"
  type        = string
  sensitive   = true
}

variable "logfire_token" {
  description = "Logfire Write Token"
  type        = string
  sensitive   = true
}

variable "langsmith_api_key" {
  type      = string
  sensitive = true
}

variable "langsmith_project" {
  type    = string
  default = "rag_scale_test"
}

variable "doc_ai_processor_id" {
  description = "The Google Cloud Document AI Processor ID"
  type        = string
}

variable "doc_ai_location" {
  description = "Document AI processor location (us or eu)"
  type        = string
  default     = "us"
}

# --- LLM GATEWAY (OPENROUTER) ---
variable "openrouter_api_key" {
  description = "OpenRouter API key (main LLM + guardrails + eval summaries)"
  type        = string
  sensitive   = true
}

variable "openrouter_model" {
  type    = string
  default = "meta-llama/llama-3.3-70b-instruct"
}

variable "openrouter_fallback_model" {
  type    = string
  default = "meta-llama/llama-3.1-8b-instruct"
}

variable "openrouter_small_model" {
  type    = string
  default = "openai/gpt-oss-20b"
}

variable "openrouter_small_fallback_model" {
  type    = string
  default = "meta-llama/llama-3.1-8b-instruct"
}

# --- EVALS ---
variable "judge_groq_api_key" {
  description = "Separate Groq key used only for RAGAS eval judging (never exhausts prod key)"
  type        = string
  sensitive   = true
}

variable "judge_model" {
  type    = string
  default = "openai/gpt-oss-120b"
}

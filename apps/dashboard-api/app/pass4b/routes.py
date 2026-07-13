from fastapi import APIRouter

from .services import (
    collector_gateway_visibility,
    ingestion_funnel,
    ml_feedback_learning_impact,
    suppression_governance,
    threat_intel_impact,
    product_executive_summary,
    opensearch_evidence_counts,
    soc_queue_reconciliation,
    source_value_classification,
    storage_lifecycle_cost,
)

router = APIRouter(prefix="/api/pass4b", tags=["Pass 4B"])


@router.get("/ingestion/funnel")
def get_ingestion_funnel():
    return ingestion_funnel()


@router.get("/collector-gateway/visibility")
def get_collector_gateway_visibility():
    return collector_gateway_visibility()


@router.get("/soc/queue-reconciliation")
def get_soc_queue_reconciliation():
    return soc_queue_reconciliation()


@router.get("/storage/lifecycle-cost")
def get_storage_lifecycle_cost():
    return storage_lifecycle_cost()



@router.get("/opensearch/evidence-counts")
def get_opensearch_evidence_counts():
    return opensearch_evidence_counts()

@router.get("/source-value-classification")
def get_source_value_classification():
    return source_value_classification()

@router.get("/kafka/topic-visibility")
def kafka_topic_visibility():
    try:
        from app.pass4b.services import get_kafka_topic_visibility
        return get_kafka_topic_visibility()
    except Exception as exc:
        from datetime import datetime, timezone
        return {
            "schema_version": "raqeeb.pass4d.kafka_visibility.v1",
            "status": "error",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "bootstrap_servers": "kafka:9092",
            "topics": [],
            "expected_topics": [
                "raw.endpoint",
                "normalized.security",
                "enriched.security",
                "alerts.security",
                "dlq.invalid"
            ],
            "error": str(exc),
            "notes": [
                "Kafka topic visibility failed safely.",
                "Dashboard must not show static Kafka topics as active unless discovered from backend."
            ]
        }

@router.get("/ml-feedback/impact")
def get_ml_feedback_learning_impact():
    return ml_feedback_learning_impact()

@router.get("/product/executive-summary")
def get_product_executive_summary():
    return product_executive_summary()


@router.get("/threat-intel/impact")
def get_threat_intel_impact():
    return threat_intel_impact()


@router.get("/suppression/governance")
def get_suppression_governance():
    return suppression_governance()




@router.get("/automation-archive/visibility")
def get_automation_archive_visibility():
    from .services import automation_archive_visibility
    return automation_archive_visibility()

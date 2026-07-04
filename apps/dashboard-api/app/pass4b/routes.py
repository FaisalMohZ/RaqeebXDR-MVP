from fastapi import APIRouter

from .services import (
    collector_gateway_visibility,
    ingestion_funnel,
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


@router.get("/source-value-classification")
def get_source_value_classification():
    return source_value_classification()

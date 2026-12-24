"""Version 1 REST API router aggregation."""

from fastapi import APIRouter

from app.api.v1.administration import router as admin_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.catalog import router as catalog_router
from app.api.v1.datasets import router as datasets_router
from app.api.v1.governance import router as governance_router
from app.api.v1.intelligence import router as intelligence_router
from app.api.v1.pipelines import router as pipelines_router
from app.api.v1.scheduled_jobs import router as scheduled_jobs_router
from app.api.v1.users import orgs_router, users_router
from app.api.v1.validation import router as validation_router

api_v1_router = APIRouter()
api_v1_router.include_router(auth_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(orgs_router)
api_v1_router.include_router(admin_router)
api_v1_router.include_router(datasets_router)
api_v1_router.include_router(validation_router)
api_v1_router.include_router(catalog_router)
api_v1_router.include_router(pipelines_router)
api_v1_router.include_router(scheduled_jobs_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(intelligence_router)
api_v1_router.include_router(governance_router)

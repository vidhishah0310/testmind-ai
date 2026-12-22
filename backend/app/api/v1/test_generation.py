from typing import Any, Dict, List

from fastapi import APIRouter, Depends, status

from app.api.deps import get_current_user, get_test_generation_service
from app.schemas.test_generation import (
    GenerateTestsRequest,
    ProvidersListResponse,
    TestGenerationRunDetailResponse,
    TestGenerationRunSummaryResponse,
    UpdateTestApprovalRequest,
    UpdateTestApprovalResponse,
)
from app.services.test_generation_service import TestGenerationService

router = APIRouter(tags=["AI Test Generation"])


@router.get("/ai/providers", response_model=ProvidersListResponse)
async def list_ai_providers(
    _current_user: Dict[str, Any] = Depends(get_current_user),
    service: TestGenerationService = Depends(get_test_generation_service),
) -> ProvidersListResponse:
    return service.list_providers()


@router.post(
    "/projects/{project_id}/tests/generate",
    response_model=TestGenerationRunDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_tests(
    project_id: str,
    payload: GenerateTestsRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: TestGenerationService = Depends(get_test_generation_service),
) -> TestGenerationRunDetailResponse:
    return await service.generate_tests(
        owner_id=current_user["_id"],
        project_id=project_id,
        payload=payload,
    )


@router.get(
    "/projects/{project_id}/test-runs",
    response_model=List[TestGenerationRunSummaryResponse],
)
async def list_test_generation_runs(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: TestGenerationService = Depends(get_test_generation_service),
) -> List[TestGenerationRunSummaryResponse]:
    return await service.list_runs(
        owner_id=current_user["_id"],
        project_id=project_id,
    )


@router.get(
    "/test-runs/{run_id}",
    response_model=TestGenerationRunDetailResponse,
)
async def get_test_generation_run(
    run_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: TestGenerationService = Depends(get_test_generation_service),
) -> TestGenerationRunDetailResponse:
    return await service.get_run(
        owner_id=current_user["_id"],
        run_id=run_id,
    )


@router.patch(
    "/generated-tests/{test_id}/approval",
    response_model=UpdateTestApprovalResponse,
)
async def update_generated_test_approval(
    test_id: str,
    payload: UpdateTestApprovalRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: TestGenerationService = Depends(get_test_generation_service),
) -> UpdateTestApprovalResponse:
    return await service.update_test_approval(
        owner_id=current_user["_id"],
        test_id=test_id,
        approval_status=payload.approval_status,
    )

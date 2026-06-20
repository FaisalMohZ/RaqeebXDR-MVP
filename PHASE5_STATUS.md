# Raqeeb XDR Phase 5 Status

## Current Branch

phase/05-isolation-forest-ml-xai

## Last Confirmed Commit

51b6dae phase 05: add xai explanation service

## Completed and Committed

### Phase 5 Block 1
Isolation Forest training foundation.

Includes:
- Feature extraction
- Training script
- Joblib model artifact generation
- Generated runtime model card
- Tracked skeleton model card

Commit:
a2f5c0f phase 05: add isolation forest training foundation

### Phase 5 Block 2
layer3-ml scoring service.

Includes:
- layer3-ml service
- Port 8087
- Consumes enriched.security
- Writes sec-ml-000001
- Publishes ml.findings
- Exposes /health
- Exposes /findings/recent

Commit:
773d8c9 phase 05: add isolation forest ml scoring service

### Phase 5 Block 3
layer3-xai explanation service.

Includes:
- layer3-xai service
- Port 8086
- Consumes ml.findings
- Writes sec-xai-000001
- Exposes /health
- Exposes /explanations/recent

Commit:
51b6dae phase 05: add xai explanation service

## Latest Runtime Validation

Validated after reverting failed dashboard-api model-card attempt:

- layer3-ml health: healthy
- layer3-xai health: healthy
- sec-ml-000001 count: 4
- sec-xai-000001 count: 3
- git working tree: clean

## Important Note

An uncommitted dashboard-api model-card endpoint attempt failed with HTTP 503 because the runtime model-card file was not correctly mounted into the dashboard-api container.

That failed attempt was reverted with:

git checkout -- apps/dashboard-api/app/main.py docker-compose.yml

No committed ML/XAI work was reverted.

## Phase 5 Remaining Work

Phase 5 is not formally tagged yet.

Remaining:
1. Decide safest model-card exposure path.
2. Validate generated model card.
3. Run final Phase 5 validation.
4. Tag v0.5-ml-xai only after all final validation passes.

## Recommendation

Do not patch dashboard-api again without a reviewed mini-design.

Safer options:
- Validate model card directly from generated/model-cards/raqeeb_iforest_v0_5.json in final Phase 5 validation.
- Or expose model card from layer3-ml, because layer3-ml owns the ML model lifecycle.
- Only touch dashboard-api again if there is a clear requirement that dashboard-api must serve the model card.

"""Handler for the offline transform_coordinates MCP tool."""

from __future__ import annotations

from pydantic import ValidationError

from fi_geo_mcp.crs import (
    is_likely_swapped_wgs84,
    is_within_finland_bbox,
    is_within_finland_point,
    transform_bbox,
    transform_point,
)
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.crs import (
    TransformCoordinatesInput,
    TransformCoordinatesOutput,
    TransformedBBox,
    TransformPointInput,
)


def handle_transform_coordinates(
    payload: TransformCoordinatesInput | dict,
) -> TransformCoordinatesOutput | ToolErrorResponse:
    """Validate and execute a single-point or bbox CRS transformation."""
    try:
        req = (
            payload
            if isinstance(payload, TransformCoordinatesInput)
            else TransformCoordinatesInput.model_validate(payload)
        )
    except ValidationError as exc:
        return ToolErrorResponse(
            error="INVALID_INPUT",
            message=exc.errors()[0]["msg"],
        )

    warnings: list[str] = []
    if req.source_crs == req.target_crs:
        warnings.append(
            f"source_crs and target_crs are identical ({req.source_crs}); returned input rounded."
        )

    try:
        if req.point is not None:
            within_fi = is_within_finland_point(req.point.x, req.point.y, req.source_crs)
            if not within_fi:
                hint = (
                    " Hint: x and y appear swapped for Finland "
                    "(expected x=lon ~19..32, y=lat ~59..70.5)."
                    if req.source_crs == "EPSG:4326"
                    and is_likely_swapped_wgs84(req.point.x, req.point.y)
                    else ""
                )
                warnings.append(
                    "Input point is outside Finland bounds; "
                    f"ETRS-TM35FIN accuracy degrades away from Finland.{hint}"
                )
            out_x, out_y = transform_point(req.point.x, req.point.y, req.source_crs, req.target_crs)
            return TransformCoordinatesOutput(
                source_crs=req.source_crs,
                target_crs=req.target_crs,
                point=TransformPointInput(x=out_x, y=out_y),
                bbox=None,
                within_finland_bounds=within_fi,
                warnings=warnings,
            )

        assert req.bbox is not None
        within_fi = is_within_finland_bbox(
            req.bbox.min_x, req.bbox.min_y, req.bbox.max_x, req.bbox.max_y, req.source_crs
        )
        if not within_fi:
            warnings.append(
                "Input bounding box extends outside Finland bounds; "
                "ETRS-TM35FIN accuracy degrades away from Finland."
            )
        out_min_x, out_min_y, out_max_x, out_max_y = transform_bbox(
            req.bbox.min_x,
            req.bbox.min_y,
            req.bbox.max_x,
            req.bbox.max_y,
            req.source_crs,
            req.target_crs,
        )
        return TransformCoordinatesOutput(
            source_crs=req.source_crs,
            target_crs=req.target_crs,
            point=None,
            bbox=TransformedBBox(
                min_x=out_min_x,
                min_y=out_min_y,
                max_x=out_max_x,
                max_y=out_max_y,
            ),
            within_finland_bounds=within_fi,
            warnings=warnings,
        )
    except FiGeoError as exc:
        return exc.to_response()

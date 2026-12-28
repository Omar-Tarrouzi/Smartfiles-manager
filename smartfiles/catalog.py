"""Search engine shared by embedded mode and the standalone Catalog."""

from flask import current_app, jsonify

from .vision import coverage


def search(snapshot, query):
    report = snapshot["report"]
    visual_report = snapshot.get("visual_report", report)
    scan_id = snapshot["scan_id"]
    library_name = snapshot["library_name"]
    body = query.copy()
    from .selection import OPERATIONS, InterpreterError, interpret, preview, validate

    semantic = body.pop("semantic", False)
    if not isinstance(semantic, bool):
        return jsonify(error="La recherche par sens doit être activée ou désactivée."), 400
    prompt = body.get("prompt")
    if "prompt" in body and (
        body.keys() - {"prompt", "operation"}
        or not isinstance(prompt, str)
        or not prompt.strip()
        or len(prompt) > 360
        or ("operation" in body and body["operation"] not in OPERATIONS)
    ):
        return jsonify(error="Saisissez une demande de 1 à 360 caractères."), 400
    from .planner import group_plan

    try:
        from .group_plan import automatic_groups, bounded_search, guided_plan, rule

        if "rules" in body and len(body) != 1:
            raise ValueError("Choisissez un seul mode.")
        operation = body.get("operation")
        groups = None
        criteria = None
        if "rules" in body:
            groups = guided_plan(body["rules"])
        elif prompt:
            criteria = bounded_search(prompt, operation)
            if not criteria:
                groups = automatic_groups(prompt, operation, report) or group_plan(
                    prompt, operation
                )
        if groups:
            common = {
                "scan_id": scan_id,
                "inventory_at": snapshot["inventory_at"],
                "coverage": coverage(report["files"], visual_report),
            }
            for group in groups:
                group.update(
                    preview(
                        report,
                        visual_report,
                        group["criteria"],
                        semantic=semantic,
                        ranking=current_app.config,
                    ),
                    **common,
                )
            missing = sum(
                f["extension"] == ".pdf" and f.get("pages") is None for f in report["files"]
            )
            return jsonify(
                groups=groups,
                unknown_pdf_pages=missing,
                library_name=library_name,
                inventory_count=len(report["files"]),
            )
        if not criteria:
            if prompt:
                # Validate model output before applying the same subject rules as guided search.
                body = validate(interpret(prompt.strip(), operation), selected_operation=operation)
            criteria = rule(body)
    except InterpreterError as error:
        return jsonify(error=str(error)), 503
    except ValueError as error:
        return jsonify(error=str(error)), 400
    if criteria["kind"] == "doublon" and not criteria["clarification"]:
        # Only Files can verify duplicate bytes against the current disk.
        return jsonify(duplicate_check=criteria), 202
    return finish(snapshot, criteria, semantic)


def finish(snapshot, criteria, semantic, duplicates=None, duplicate_partial=False):
    from .selection import preview

    report = snapshot["report"]
    visual_report = snapshot.get("visual_report", report)
    scan_id = snapshot["scan_id"]
    result = preview(
        report,
        visual_report,
        criteria,
        semantic=semantic,
        duplicates=duplicates,
        ranking=current_app.config,
    )
    return jsonify(
        **result,
        duplicate_partial=duplicate_partial,
        scan_id=scan_id,
        inventory_at=snapshot["inventory_at"],
        coverage=coverage(report["files"], visual_report),
    )

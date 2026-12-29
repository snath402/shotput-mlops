"""Streamlit dashboard for project status and local attempt artifacts."""

from __future__ import annotations

import html
import os
from io import BytesIO

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
import streamlit.components.v1 as components


API_URL = os.environ.get("SHOTPUT_API_URL", "http://127.0.0.1:8000").rstrip("/")
ASSET_LABELS = {
    "knee_angles": "Knee angles",
    "landmark_frames": "Landmark frames",
}


@st.cache_data(ttl=30, show_spinner=False)
def api_get(path: str):
    response = requests.get(f"{API_URL}{path}", timeout=10)
    response.raise_for_status()
    return response.json()


def phase_timeline_svg(events: list[dict], frame_count: int) -> str:
    width = 1000
    left = 250
    right = 28
    top = 36
    row_height = 34
    height = top + row_height * len(events) + 34
    plot_width = width - left - right

    def x_for(frame: int) -> float:
        return left + plot_width * frame / max(frame_count - 1, 1)

    colors = {
        "visible": "#16a36a",
        "ambiguous": "#e6a700",
        "not_visible": "#9299a3",
        "not_observed": "#9299a3",
    }
    release = next(
        (
            event for event in events
            if event["event_name"] == "release"
            and event["candidate_start_frame"] is not None
        ),
        None,
    )
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        'aria-label="Candidate phase events by source video frame" '
        'xmlns="http://www.w3.org/2000/svg">',
        '<style>text{font-family:Arial,sans-serif;fill:#344054}'
        '.small{font-size:12px}.label{font-size:14px}.axis{stroke:#d0d5dd}'
        '</style>',
    ]
    for tick in (0, frame_count - 1):
        x = x_for(tick)
        parts.append(
            f'<line x1="{x:.1f}" y1="{top-8}" x2="{x:.1f}" '
            f'y2="{height-22}" class="axis"/>'
            f'<text x="{x:.1f}" y="{height-5}" text-anchor="middle" '
            f'class="small">{tick}</text>'
        )
    if release is not None:
        release_x = x_for(release["candidate_start_frame"])
        parts.append(
            f'<line x1="{release_x:.1f}" y1="{top-12}" '
            f'x2="{release_x:.1f}" y2="{height-20}" '
            'stroke="#d92d20" stroke-width="2" stroke-dasharray="5 4"/>'
            f'<text x="{release_x+5:.1f}" y="14" class="small" '
            'fill="#b42318">release</text>'
        )

    for index, event in enumerate(events):
        y = top + index * row_height
        label = html.escape(event["event_name"].replace("_", " "))
        outcome = html.escape(event["outcome"].replace("_", " "))
        start = event["candidate_start_frame"]
        end = event["candidate_end_frame"]
        color = "#2878bd" if event["source"] == "existing_human" else colors.get(
            event["outcome"], "#9299a3"
        )
        parts.append(
            f'<text x="{left-12}" y="{y+5}" text-anchor="end" '
            f'class="label">{label}</text>'
        )
        if start is not None:
            x1 = x_for(start)
            x2 = x_for(end if end is not None else start)
            if x2 - x1 < 3:
                parts.append(
                    f'<circle cx="{(x1+x2)/2:.1f}" cy="{y}" r="6" '
                    f'fill="{color}"><title>{label}: frame {start} '
                    f'({outcome})</title></circle>'
                )
            else:
                parts.append(
                    f'<rect x="{x1:.1f}" y="{y-7}" width="{x2-x1:.1f}" '
                    f'height="14" rx="6" fill="{color}">'
                    f'<title>{label}: frames {start}–{end} ({outcome})'
                    '</title></rect>'
                )
        else:
            parts.append(
                f'<text x="{left+8}" y="{y+5}" class="small" '
                f'fill="{color}">{outcome}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


def build_signal_figure(
    series: list[dict],
    metrics: list[dict],
    selected_fields: list[str],
    y_axis_title: str,
    release_frame: int | None,
) -> go.Figure:
    figure = go.Figure()
    metric_by_field = {metric["field"]: metric for metric in metrics}
    label_positions = ["top center", "bottom center", "top right", "bottom right"]
    colors = ["#176B87", "#D65A45", "#2E8B72", "#8B6FA8"]

    for index, field in enumerate(selected_fields):
        metric = metric_by_field[field]
        color = colors[index % len(colors)]
        points = [point for point in series if point.get(field) is not None]
        if not points:
            continue
        figure.add_trace(go.Scatter(
            x=[point["seconds_from_release"] for point in points],
            y=[point[field] for point in points],
            customdata=[point["frame_index"] for point in points],
            mode="lines+markers",
            name=metric["label"],
            line={"color": color, "width": 2},
            marker={"size": 5, "color": color},
            hovertemplate=(
                "%{fullData.name}<br>Frame %{customdata}<br>"
                "%{x:+.3f} s from release<br>%{y:.2f} "
                f'{metric["unit"]}<extra></extra>'
            ),
        ))
        release_value = metric.get("release_value")
        if release_value is not None:
            precision = 1 if metric["unit"] == "degrees" else 2
            figure.add_trace(go.Scatter(
                x=[0],
                y=[release_value],
                mode="markers+text",
                text=[f"{release_value:.{precision}f}"],
                textposition=label_positions[index % len(label_positions)],
                textfont={"color": color, "size": 11},
                name=f'{metric["label"]} at release',
                showlegend=False,
                marker={
                    "size": 9, "symbol": "diamond", "color": color,
                    "line": {"width": 1, "color": "white"},
                },
                hovertemplate=(
                    f'{metric["label"]} at release<br>'
                    f'Frame {release_frame if release_frame is not None else "unavailable"}'
                    f'<br>%{{y:.{precision}f}} {metric["unit"]}<extra></extra>'
                ),
            ))

    figure.add_vline(
        x=0, line_color="#d94841", line_dash="dash", line_width=1.5,
        annotation_text="Release", annotation_position="top left",
    )
    figure.update_layout(
        template="plotly_white",
        height=420,
        hovermode="x unified",
        margin={"l": 48, "r": 20, "t": 35, "b": 20},
        legend={"orientation": "h", "y": 1.08, "x": 0},
    )
    figure.update_xaxes(
        title_text="Seconds from annotated release",
        rangeslider={"visible": True, "thickness": 0.08},
    )
    figure.update_yaxes(title_text=y_axis_title, automargin=True)
    return figure


st.set_page_config(page_title="Shotput MLOps progress", page_icon="📊", layout="wide")
st.title("Shotput MLOps · Project progress")
st.caption("Local project status and curated attempt-review artifacts.")

if st.button("Refresh project data"):
    st.cache_data.clear()

try:
    overview = api_get("/api/overview")
    backlog = api_get("/api/backlog")
    progress = api_get("/api/progress")
    attempts = api_get("/api/attempts")
    rule_review_contract = api_get("/api/rule-review/contract")
except requests.RequestException as exc:
    st.error(f"Could not reach the progress API at {API_URL}: {exc}")
    st.info("Start the API and Streamlit services using the dashboard instructions in README.md.")
    st.stop()

completed_tasks = overview["backlog_statuses"].get("Done", 0)
metric_columns = st.columns(4)
metric_columns[0].metric("Backlog tasks", overview["backlog_total"])
metric_columns[1].metric("Backlog marked done", completed_tasks)
metric_columns[2].metric("Progress log entries", overview["progress_entries"])
metric_columns[3].metric(
    "Attempts with all review artifacts",
    f'{overview["attempts_complete"]} / {overview["attempts_total"]}',
)

left, right = st.columns((1, 2))
with left:
    st.subheader("Backlog status")
    status_counts = overview["backlog_statuses"]
    if status_counts:
        st.bar_chart(pd.DataFrame(
            {"Tasks": status_counts.values()}, index=list(status_counts.keys())
        ))
    else:
        st.info("No backlog items found.")

with right:
    st.subheader("Current backlog")
    if backlog:
        st.dataframe(
            pd.DataFrame(backlog)[["Summary", "Priority", "Status", "Labels"]],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No backlog items found.")

with st.expander("Rule evidence review contract"):
    st.caption(
        f'Contract version {rule_review_contract["contract_version"]}. '
        "No rule criteria or attempt-level rule findings are currently loaded."
    )
    st.dataframe(
        pd.DataFrame(rule_review_contract["statuses"]).rename(columns={
            "value": "State",
            "description": "Meaning",
        }),
        use_container_width=True,
        hide_index=True,
    )
    st.write("Rule provenance:", ", ".join(rule_review_contract["rule_source_fields"]))
    st.write("Frame evidence:", ", ".join(rule_review_contract["frame_evidence_fields"]))
    st.write("Adjudication trace:", ", ".join(rule_review_contract["adjudication_fields"]))
    st.warning(rule_review_contract["official_judging_prohibition"])

st.subheader("Attempt pipeline status")
if attempts:
    attempt_rows = [{
        "Athlete": item["athlete_id"],
        "Session": item["session_id"],
        "Attempt": item["attempt_id"],
        "Status": item["status"],
        "Manifest": item["manifest_status"],
        "Release frame": (
            f'{item["release_frame"]} ({item["release_frame_source"]})'
            if item["release_frame"] is not None
            else "unavailable"
        ),
        "Knee plot": item["assets"]["knee_angles"],
        "Landmark frames": item["assets"]["landmark_frames"],
    } for item in attempts]
    st.dataframe(pd.DataFrame(attempt_rows), use_container_width=True, hide_index=True)

    selected_index = st.selectbox(
        "Preview attempt",
        range(len(attempts)),
        format_func=lambda index: (
            f'{attempts[index]["athlete_id"]} · {attempts[index]["attempt_id"]}'
        ),
    )
    selected = attempts[selected_index]
    attempt_url = (
        f'/api/attempts/{selected["athlete_id"]}/{selected["session_id"]}/'
        f'{selected["technique"]}/{selected["attempt_id"]}'
    )
    try:
        review = api_get(f"{attempt_url}/review")
    except requests.RequestException as exc:
        st.error(f"Could not load attempt measurements: {exc}")
        review = None
    try:
        insights = api_get(f"{attempt_url}/insights")
    except requests.RequestException as exc:
        st.error(f"Could not load phase and reliability insights: {exc}")
        insights = None
    try:
        advanced_outputs = api_get(f"{attempt_url}/advanced-outputs")
    except requests.RequestException as exc:
        st.error(f"Could not load release and angular-momentum outputs: {exc}")
        advanced_outputs = None

    st.subheader("Phase timeline & pose reliability")
    if insights is None:
        st.info("Phase and reliability insights could not be loaded.")
    elif not insights["available"]:
        st.info(
            "No phase-event or reliability audit rows are available for this attempt."
        )
    else:
        events = insights["events"]
        reliability = insights["reliability"]
        confirmed_count = sum(
            event["source"] == "existing_human" for event in events
        )
        pending_count = sum(
            event["review_status"] == "needs_human_confirmation"
            for event in events
        )
        event_metrics = st.columns(3)
        event_metrics[0].metric("Events in review", len(events))
        event_metrics[1].metric("Existing human-confirmed", confirmed_count)
        event_metrics[2].metric("Candidates to confirm", pending_count)
        st.caption(
            "Bars show candidate frame ranges in the source clip. Green = visually "
            "visible candidate; amber = ambiguous; gray = not visible; blue = "
            "pre-existing human annotation. Candidates are not confirmed labels."
        )
        if insights["frame_count"]:
            components.html(
                phase_timeline_svg(events, insights["frame_count"]),
                height=70 + 34 * len(events),
                scrolling=False,
            )
        else:
            st.info("Frame count is unavailable; the phase timeline cannot be scaled.")

        st.markdown("#### Signal reliability")
        if not reliability:
            st.info("No pose reliability audit rows are available for this attempt.")
        else:
            status_counts = (
                pd.Series([item["usability"] for item in reliability])
                .value_counts()
                .rename_axis("Assessment")
                .to_frame("Signals")
            )
            reliability_left, reliability_right = st.columns((1, 2))
            with reliability_left:
                st.bar_chart(status_counts, height=230)
            with reliability_right:
                st.dataframe(
                    pd.DataFrame([{
                        "Signal": item["signal"].replace("_", " ").title(),
                        "View": item["camera_view"],
                        "Assessment": item["usability"].replace("_", " "),
                        "Evidence": item["visibility_evidence"],
                        "Review note": item["reason_or_note"],
                    } for item in reliability]),
                    use_container_width=True,
                    hide_index=True,
                )
            st.caption(
                "The chart counts audit assessment categories; it is not a quality "
                "score. Landmark visibility does not validate anatomical angles, "
                "and image-motion speeds are not physical speeds."
            )
        with st.expander("Phase event details and review notes"):
            st.dataframe(
                pd.DataFrame([{
                    "Event": event["event_name"],
                    "Outcome": event["outcome"],
                    "Candidate frames": (
                        f'{event["candidate_start_frame"]}–'
                        f'{event["candidate_end_frame"]}'
                        if event["candidate_start_frame"] is not None
                        and event["candidate_end_frame"] is not None
                        else "not assigned"
                    ),
                    "Source": event["source"],
                    "Review status": event["review_status"],
                    "Note": event["note"],
                } for event in events]),
                use_container_width=True,
                hide_index=True,
            )

    st.subheader("Release, trajectory & angular momentum")
    if advanced_outputs is None:
        st.info("Release-parameter and angular-momentum outputs are unavailable.")
    else:
        for key, label in (
            ("release_parameters", "3D release parameters"),
            ("angular_momentum", "Whole-body angular momentum"),
            ("shot_trajectory", "Shot landing and distance"),
        ):
            result = advanced_outputs[key]
            st.markdown(f"#### {label}")
            if result["quality_status"] == "estimate":
                values = result["values"]
                if key == "release_parameters":
                    columns = st.columns(3)
                    columns[0].metric("Speed", f'{values["speed_m_s"]:.2f} m/s')
                    columns[1].metric(
                        "Elevation", f'{values["elevation_angle_deg"]:.1f}°'
                    )
                    columns[2].metric(
                        "Direction", f'{values["horizontal_direction_deg"]:.1f}°'
                    )
                elif key == "angular_momentum":
                    total = values["total"]
                    columns = st.columns(3)
                    for column, axis, value in zip(columns, ("X", "Y", "Z"), total):
                        column.metric(
                            f"Total {axis}",
                            f'{value:.3f} {result["units"]}',
                        )
                else:
                    st.metric("Estimated distance", f'{values["estimated_distance_m"]:.2f} m')
                    low, high = values["distance_interval_m"]
                    st.caption(f'Bounded interval: {low:.2f}–{high:.2f} m. '
                               f'First ground contact: frame {values["first_contact_frame"]}.')
                st.warning(
                    "Estimate only; not a qualified measurement. "
                    f'Uncertainty: {result["uncertainty_status"]}. {result["reason"]}'
                )
            elif result["quality_status"] == "insufficient_evidence":
                st.warning(f'Insufficient evidence: {result["reason"]}')
            else:
                st.info(f'Unavailable: {result["reason"]}')

    st.subheader("Validation against reviewed evidence")
    for key, label in (("event_validation", "Event candidates"), ("pose_validation", "2D pose angles")):
        result = advanced_outputs.get(key) if advanced_outputs else None
        st.markdown(f"#### {label}")
        if not result or result["quality_status"] == "unavailable":
            st.info("No reviewed validation data are available.")
        elif result["quality_status"] != "review_comparison":
            st.warning(f'Insufficient evidence: {result["reason"]}')
        else:
            values = result["values"]
            if key == "event_validation":
                st.write(f'Event type: {values["event_type"]}; reviewed frames: {values["reviewed_frame_count"]}')
                st.write(f'Matched: {values["true_positives"]}; unmatched candidates: {values["false_positives"]}; '
                         f'missed references: {values["false_negatives"]}; outside reviewed coverage: {values["excluded_predictions"]}')
            else:
                st.write(f'{values["side"]} knee: {values["paired_frames"]} paired frames; '
                         f'{values["missing_prediction_frames"]} missing predictions')
                if values["mean_absolute_error_deg"] is not None:
                    st.write(f'Mean absolute image-plane error: {values["mean_absolute_error_deg"]:.1f}°')
            st.caption(result["reason"])

    st.subheader("Rule evidence review")
    rule_review = advanced_outputs.get("rule_review") if advanced_outputs else None
    if not rule_review or rule_review["quality_status"] == "unavailable":
        st.info("Rule-review evidence is unavailable for this attempt.")
    elif rule_review["quality_status"] != "review":
        st.warning(f'Insufficient evidence: {rule_review["reason"]}')
    else:
        st.warning(rule_review["reason"])
        for check in rule_review["checks"]:
            with st.expander(f'{check["check_id"]}: {check["outcome"].replace("_", " ")}'):
                st.write(f'{check["source_name"]}, {check["source_edition"]}, '
                         f'{check["source_rule_reference"]} ({check["specification_version"]})')
                if check.get("reason"):
                    st.write(check["reason"])
                st.write(f'Camera coverage: {check["camera_coverage"]}')
                st.write(f'Confidence: {check["confidence"] if check["confidence"] is not None else "unknown"}')
                st.write(f'Adjudication: {check["adjudication_status"]}' +
                         (f' — {check["adjudication_decision"]}' if check["adjudication_decision"] else ""))
                for frame in check["frames"]:
                    st.caption(f'{frame["camera_id"]}: frames {frame["start_frame"]}–{frame["end_frame"]}')

    excluded_signals = (
        set(review.get("excluded_signals", {})) if review is not None else set()
    )
    show_knee_plot = (
        review is not None
        and not review.get("unavailable_reason")
        and not excluded_signals.intersection({
            "throw_knee_angle_deg", "support_knee_angle_deg",
        })
    )
    image_columns = st.columns(2)
    image_assets = {
        name: label for name, label in ASSET_LABELS.items()
        if name != "knee_angles" or show_knee_plot
    }
    for column, (asset_name, label) in zip(image_columns, image_assets.items()):
        with column:
            st.markdown(f"**{label}**")
            if not selected["assets"][asset_name]:
                st.caption("Artifact not available for this attempt.")
                continue
            try:
                response = requests.get(
                    f"{API_URL}{attempt_url}/assets/{asset_name}", timeout=10
                )
                response.raise_for_status()
            except requests.RequestException as exc:
                st.error(f"Could not load {label.lower()}: {exc}")
            else:
                st.image(BytesIO(response.content), use_container_width=True)

    st.subheader("What the measurements show")
    if review is not None:
        if review.get("camera_view"):
            st.info(
                f'Camera view: {review["camera_view"]} '
                f'(classified as {review["camera_view_category"]})'
            )
        else:
            st.info("Camera view: unknown (not recorded)")
        st.caption(review.get("measurement_quality_notice", ""))
        if review.get("unavailable_reason"):
            st.warning(review["unavailable_reason"])
        else:
            if excluded_signals:
                st.warning(
                    "One or more measurements are marked not assessed. "
                    "Static angle plots are suppressed where they would show excluded readings."
                )
            release_frame = review.get("release_frame")
            release_source = review.get("release_frame_source") or "source unavailable"
            if release_frame is not None:
                st.caption(
                    f"Release frame {release_frame}, read from {release_source}. "
                    "The pre-release reference is the median from −0.30 to −0.05 s."
                )
            st.caption(review["observed_range_scope"])
            st.markdown("#### Knee angles")
            knee_findings = review["knee_angles"]
            if knee_findings:
                knee_rows = [{
                    "Side": metric["label"],
                    "Unit": metric["unit"],
                    "At release": (
                        f'{metric["release_value"]:.1f}°'
                        if metric["release_value"] is not None else "not available"
                    ),
                    "Pre-release median": (
                        f'{metric["prior_median"]:.1f}°'
                        if metric["prior_median"] is not None else "not available"
                    ),
                    "Observed range": (
                        f'{metric["range_min"]:.1f}–{metric["range_max"]:.1f}°'
                        if metric["range_min"] is not None else "not available"
                    ),
                    "Samples": metric["samples"],
                    "Quality": metric["quality_status"].replace("_", " "),
                    "Qualification": metric["quality_reason"],
                } for metric in knee_findings]
                st.dataframe(
                    pd.DataFrame(knee_rows), use_container_width=True, hide_index=True
                )
            st.caption(
                "Knee values are 2D projected landmark angles. Visibility gaps and camera "
                "perspective affect them; they are not anatomical 3D angles, a score, "
                "or a clinical measurement."
            )

            st.markdown("#### Kinetic-chain signals")
            chain = review["kinetic_chain"]
            if chain:
                chain_rows = [{
                    "Signal": metric["label"],
                    "Unit": metric["unit"],
                    "At release": (
                        f'{metric["release_value"]:.2f}'
                        if metric["release_value"] is not None
                        else "not assessed" if metric["not_assessed_reason"]
                        else "not available"
                    ),
                    "Pre-release median": (
                        f'{metric["prior_median"]:.2f}'
                        if metric["prior_median"] is not None else "not available"
                    ),
                    "Observed range": (
                        f'{metric["range_min"]:.2f}–{metric["range_max"]:.2f}'
                        if metric["range_min"] is not None else "not available"
                    ),
                    "Samples": metric["samples"],
                    "Quality": metric["quality_status"].replace("_", " "),
                    "Qualification": (
                        metric["not_assessed_reason"] or metric["quality_reason"]
                    ),
                } for metric in chain]
                st.dataframe(
                    pd.DataFrame(chain_rows), use_container_width=True, hide_index=True
                )
                for metric in chain:
                    if metric["not_assessed_reason"]:
                        st.warning(
                            f'{metric["label"]} not assessed: '
                            f'{metric["not_assessed_reason"]}'
                        )
            st.caption(
                "Speeds are normalized image motion in torso lengths/s (s⁻¹), not m/s. "
                "Large one-frame spikes can be landmark jitter; check them against the "
                "annotated frames. These signals do not measure force or prove a kinetic sequence."
            )
            st.markdown("#### Interactive release-aligned plots")
            plot_series = review["series"]
            available_fields = set(plot_series[0]) if plot_series else set()
            knee_plot_metrics = [
                metric for metric in knee_findings
                if metric["samples"] > 0
                and metric["field"] not in excluded_signals
                and metric["field"] in available_fields
            ]
            if knee_plot_metrics:
                knee_fields = [metric["field"] for metric in knee_plot_metrics]
                selected_knees = st.multiselect(
                    "Knee-angle series",
                    options=knee_fields,
                    default=knee_fields,
                    format_func=lambda field: next(
                        metric["label"] for metric in knee_plot_metrics
                        if metric["field"] == field
                    ),
                    key=f'knee-signals-{selected["attempt_id"]}',
                )
                if selected_knees:
                    st.plotly_chart(
                        build_signal_figure(
                            plot_series, knee_plot_metrics, selected_knees,
                            "2D projected angle (degrees)", review.get("release_frame"),
                        ),
                        use_container_width=True,
                        config={"displaylogo": False},
                        key=f'knee-chart-{selected["attempt_id"]}',
                    )
            else:
                st.info("No quality-qualified knee-angle samples are available to plot.")

            separation = review.get("hip_shoulder_separation")
            kinetic_plot_metrics = [*chain]
            if separation is not None:
                kinetic_plot_metrics.append(separation)
            kinetic_plot_metrics = [
                metric for metric in kinetic_plot_metrics
                if metric["samples"] > 0
                and metric["field"] not in excluded_signals
                and metric["field"] in available_fields
            ]
            metrics_by_unit: dict[str, list[dict]] = {}
            for metric in kinetic_plot_metrics:
                metrics_by_unit.setdefault(metric["unit"], []).append(metric)
            if metrics_by_unit:
                selected_unit = st.radio(
                    "Kinetic-chain signal units",
                    options=list(metrics_by_unit),
                    horizontal=True,
                    key=f'kinetic-units-{selected["attempt_id"]}',
                )
                unit_metrics = metrics_by_unit[selected_unit]
                unit_fields = [metric["field"] for metric in unit_metrics]
                selected_signals = st.multiselect(
                    "Signals to show",
                    options=unit_fields,
                    default=unit_fields,
                    format_func=lambda field: next(
                        metric["label"] for metric in unit_metrics
                        if metric["field"] == field
                    ),
                    key=(
                        f'kinetic-signals-{selected["attempt_id"]}-'
                        f'{selected_unit}'
                    ),
                )
                if selected_signals:
                    st.plotly_chart(
                        build_signal_figure(
                            plot_series, unit_metrics, selected_signals,
                            (
                                "2D projected angle (degrees)"
                                if selected_unit == "degrees" else selected_unit
                            ),
                            review.get("release_frame"),
                        ),
                        use_container_width=True,
                        config={"displaylogo": False},
                        key=f'kinetic-chart-{selected["attempt_id"]}',
                    )
            elif not knee_plot_metrics:
                st.info("No quality-qualified kinetic-chain samples are available to plot.")

            st.markdown("#### Hip–shoulder separation")
            if separation:
                signed = separation["release_value"]
                absolute = separation["absolute_release_value"]
                quality = separation.get("hip_proxy_quality")
                st.caption(
                    f'Hip-axis quality coverage: {separation["valid_hip_proxy_samples"]} '
                    f'of {separation["window_samples"]} samples '
                    f'({separation["quality_coverage_percent"]:.0f}%). This is data '
                    "coverage, not a percentage of effective separation."
                )
                if signed is None:
                    st.info("No hip–shoulder separation estimate is available at release.")
                else:
                    absolute_text = (
                        f"{absolute:.1f}° absolute"
                        if absolute is not None else "absolute value unavailable"
                    )
                    maximum = separation["maximum_absolute_in_window"]
                    maximum_text = (
                        f" The largest absolute quality-passed sample in the review window was "
                        f"{maximum:.1f}° at {separation['maximum_absolute_seconds']:+.2f} s."
                        if maximum is not None else ""
                    )
                    st.write(
                        f"At release, the projected shoulder-to-pelvis axis difference was "
                        f"{signed:.1f}° signed ({absolute_text}).{maximum_text}"
                    )
                if quality is None:
                    st.warning(
                        "A separate hip-axis visibility/span quality check was unavailable "
                        "for the release frame."
                    )
                elif not quality["usable_at_release"]:
                    st.warning(
                        "The hip-axis quality check flagged the release frame: "
                        f'{quality["quality_at_release"] or "quality issue unspecified"}. '
                        "Treat the separation estimate as unreliable."
                    )
                else:
                    st.success(
                        "The hip-axis visibility/span check passed at release. "
                        "This remains a 2D image-plane proxy, not a 3D trunk-twist measurement."
                    )
                st.caption(separation["interpretation_note"])
                st.caption(
                    "The plotted separation signal includes only frames passing the "
                    "hip-proxy visibility/span check. A peak can still be a one-frame "
                    "landmark outlier."
                )
else:
    st.info("No processed athlete attempts found yet.")

st.subheader("Project progress log")
if progress:
    st.dataframe(
        pd.DataFrame(progress).rename(columns={
            "entry_id": "ID",
            "date_or_period": "Date",
            "phase": "Phase",
            "task": "Task",
            "what_was_done": "Completed work",
            "status": "Status",
            "next_action": "Next action",
        }),
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("No project progress entries found.")

st.caption(
    "Review images are 2D movement evidence, not technique scores. "
    "The API does not serve source videos, annotation files, or raw analysis CSVs."
)

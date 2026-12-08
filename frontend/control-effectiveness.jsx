import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

const outcomes = {
  failure_observed: ["Failure observed", "tier-unacceptable", "Investigate failed checks and record remediation."],
  inconclusive: ["Inconclusive", "tier-high", "Obtain sufficient evidence and retest."],
  pass_observed: ["Pass observed", "tier-minimal", "Maintain periodic testing."],
  stale: ["Stale evidence", "tier-high", "Repeat the control check."],
  no_evidence: ["No evidence", "tier-high", "Confirm applicability and collect evidence."],
};
const columns = ["Control", "Evidence status", "Pass / fail / inconclusive",
  "Observed pass rate", "Last checked (UTC)", "Recommended follow-up"];

function EvidenceTable({ controls }) {
  return (
    <div className="table-scroll">
      <table>
        <thead><tr>{columns.map((title) => <th scope="col" key={title}>{title}</th>)}</tr></thead>
        <tbody>
          {controls.map((control) => {
            const [label, tier, action] = outcomes[control.status] ?? ["Unknown", "tier-high", "Review evidence."];
            return (
              <tr key={control.control_id}>
                <td>{control.control_id} · {control.description}</td>
                <td><span className={`badge ${tier}`}>{label}</span></td>
                <td>{[control.passed, control.failed, control.inconclusive].join(" / ")}</td>
                <td>{control.pass_rate_percent == null ? "Not measured" : `${control.pass_rate_percent}%`}</td>
                <td>{control.last_checked || "None"}</td>
                <td>{action}{control.future_dated ? ` Review future-dated records: ${control.future_dated}.` : ""}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ControlEffectiveness({ request }) {
  const [days, setDays] = useState("90");
  const [query, setQuery] = useState({ days: "90" });
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    request("/control-effectiveness?freshness_days=" + encodeURIComponent(query.days)).then(
      (value) => { if (current) setReport(value); },
      (failure) => { if (current) setError(failure.message); },
    );
    return () => { current = false; };
  }, [query, request]);

  function refresh(event) {
    event.preventDefault();
    setReport(null);
    setError("");
    setQuery({ days });
  }

  function download() {
    const address = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = address;
    link.download = `control-effectiveness-${report.as_of}.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(address), 1000);
  }

  const gate = report?.gateway_verifications;
  return (
    <>
      <h2>Control effectiveness</h2>
      <p>Recorded outcomes and evidence gaps. Compliance certification is outside this report’s scope.</p>
      <form onSubmit={refresh}>
        <label htmlFor="control-effectiveness-days">Evidence window</label>
        <select id="control-effectiveness-days" value={days} onChange={(event) => setDays(event.target.value)}>
          {[30, 90, 180, 366].map((value) => <option key={value} value={value}>{value} days</option>)}
        </select>
        <button type="submit">Refresh report</button>
      </form>
      <p role="status">
        {report ? `${report.controls_with_current_evidence} of ${report.catalogue_controls} catalogue controls have current evidence · ${report.window_start} to ${report.as_of} UTC.`
          : error ? "" : "Loading evidence…"}
      </p>
      {error && <p role="alert">Report unavailable: {error}</p>}
      {report && <>
        <EvidenceTable controls={report.controls} />
        <p>{report.limitations}</p>
        {gate && <p>Gateway verification: {gate.matched} matched, {gate.mismatched} mismatched distinct decisions. {gate.limitations}</p>}
      </>}
      <button id="control-effectiveness-download" className="secondary" type="button" disabled={!report}
        onClick={download}>Download JSON report</button>
    </>
  );
}

let root;
export function showControlEffectiveness(container, request) {
  root ??= createRoot(container);
  root.render(<ControlEffectiveness request={request} />);
}

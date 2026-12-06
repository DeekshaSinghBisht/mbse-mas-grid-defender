//! Perception-style input validation (SIMULATION ONLY).
//!
//! Mirrors the Python perception layer: measurements are classified and
//! anything that is missing, non-finite, stale or malformed is rejected
//! (fail closed) rather than defaulted.

/// Freshness / validity verdict for a single simulated measurement.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum MeasurementStatus {
    Ok,
    Missing,
    NonFinite,
    Stale,
    Malformed,
}

/// Validate a simulated measurement sample.
///
/// * `value` - `None` means the channel reported nothing (dropout).
/// * `sample_age_ms` - age of the sample relative to "now".
/// * `max_age_ms` - freshness bound.
pub fn validate_measurement(
    value: Option<f64>,
    sample_age_ms: i64,
    max_age_ms: u64,
    malformed: bool,
) -> MeasurementStatus {
    if malformed {
        return MeasurementStatus::Malformed;
    }
    let v = match value {
        None => return MeasurementStatus::Missing,
        Some(v) => v,
    };
    if !v.is_finite() {
        return MeasurementStatus::NonFinite;
    }
    if sample_age_ms < 0 {
        // A sample from the future is treated as malformed clock state.
        return MeasurementStatus::Malformed;
    }
    if (sample_age_ms as u64) > max_age_ms {
        return MeasurementStatus::Stale;
    }
    MeasurementStatus::Ok
}

/// Corroborate two readings within a tolerance (pu). Fail closed on any
/// unusable channel.
pub fn agree(a: Option<f64>, b: Option<f64>, tolerance_pu: f64) -> Result<f64, &'static str> {
    if !tolerance_pu.is_finite() || tolerance_pu < 0.0 {
        return Err("bad_tolerance");
    }
    let (a, b) = match (a, b) {
        (Some(a), Some(b)) => (a, b),
        _ => return Err("channel_unusable"),
    };
    if !a.is_finite() || !b.is_finite() {
        return Err("channel_unusable");
    }
    let spread = (a - b).abs();
    if spread <= tolerance_pu + f64::EPSILON {
        Ok(spread)
    } else {
        Err("disagreement")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ok_and_stale_and_missing() {
        assert_eq!(
            validate_measurement(Some(0.9), 100, 1000, false),
            MeasurementStatus::Ok
        );
        assert_eq!(
            validate_measurement(Some(0.9), 1001, 1000, false),
            MeasurementStatus::Stale
        );
        assert_eq!(
            validate_measurement(None, 0, 1000, false),
            MeasurementStatus::Missing
        );
        assert_eq!(
            validate_measurement(Some(f64::NAN), 0, 1000, false),
            MeasurementStatus::NonFinite
        );
        assert_eq!(
            validate_measurement(Some(0.9), 0, 1000, true),
            MeasurementStatus::Malformed
        );
    }

    #[test]
    fn agreement_rules() {
        assert!(agree(Some(0.91), Some(0.915), 0.01).is_ok());
        assert!(agree(Some(0.91), Some(0.93), 0.01).is_err());
        assert!(agree(None, Some(0.91), 0.01).is_err());
        assert!(agree(Some(f64::INFINITY), Some(0.91), 0.01).is_err());
    }
}

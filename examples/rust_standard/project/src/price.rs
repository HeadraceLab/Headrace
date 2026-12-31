/// The VAT added to every total, in percent.
pub const VAT_PERCENT: u64 = 25;

/// A price with VAT added.
pub fn with_vat(cents: u64) -> u64 {
    cents * (100 + VAT_PERCENT) / 100
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn with_vat_adds_a_quarter() {
        assert_eq!(with_vat(80), 100);
    }
}

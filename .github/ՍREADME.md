# ARAKS — Hedge Mode & Risk Management

An offline quantitative finance research tool for hedge-mode position analysis, recovery scenarios and financial risk assessment.

## Key Features

- Long and short position analysis
- Hedge mode and recovery scenarios
- Leverage and margin calculations
- Trading fees and funding analysis
- Mathematical risk calculation engine
- JSON scenario import and export
- Structured input validation
- Offline financial simulation

## Verification

Release: Cycle 5B / R-43

Reported release test results:

- 297 regression tests passed
- 13/13 mathematical verification suites passed
- 19/19 standalone scenario I/O checks passed
- 138 nonvisual UI checks passed, 1 skipped

[Release Audit](../RELEASE_AUDIT.md)

## Getting Started

Requires Python 3.10 or newer.

Windows: Run `START_WINDOWS.bat`.

macOS/Linux: Run `sh START_MAC_LINUX.sh`.

Internet access is required for dependency installation.

[Armenian instructions](../00_START_HERE_HY.md)

## Development Approach

Designed by Grigor Hindoyan using AI-assisted development, mathematical verification, systematic testing and iterative improvement.

## Limitations

Native Streamlit and browser verification remain pending.

For research and simulation only.
No real-money orders or exchange connectivity.
Live trading: NO-GO.

## License

MIT License

Copyright (c) 2026 Grigor Hindoyan

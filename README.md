# SDRconnect IQ Visualiser

A lightweight Python tool to visualise real-time IQ constellation plots from SDRconnect using the WebSocket API.

## About
This tool was created to provide a simple constellation display for SDRconnect users without the complexity of GNU Radio. It is ideal for monitoring signal quality and modulation shapes of strong signals (Broadcast FM/AM, Airband, etc.).

## How to Use
1. Open **SDRconnect** (v1.08+).
2. Go to **Preferences** and enable the **WebSocket Server**.
3. Run this script: `python sdrConnectIQvisualiser.py` (or use the standalone `.exe` available [here](https://github.com/IanHenry/sdrconnect-iq-visualiser/releases/latest)).

## Planned Improvements (Roadmap)
This project started as a "one-afternoon" build. I welcome contributions to:
- [ ] Improve the "VFO re-centering" logic to be smoother.
- [ ] Add support for selectable decimation/sample rates.
- [ ] Implement persistent user settings/presets.

## License
MIT License - see [LICENSE](LICENSE) for details.


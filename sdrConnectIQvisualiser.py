import subprocess, sys, importlib

# --- SELF-INSTALLING BOOTSTRAPPER ---
def setup_environment():
    required = ["websockets", "numpy", "matplotlib", "scipy"]
    for lib in required:
        try:
            importlib.import_module(lib)
        except ImportError:
            print(f"RadCom Basic IQ Visualiser: Installing missing library '{lib}'...")
            subprocess.check_call([sys.executable, "-m", "pip", "install", lib])

setup_environment()

# --- MAIN SCRIPT ---
import asyncio, json, websockets, threading, time
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.widgets import Slider, Button

HOST = "ws://127.0.0.1:5454"

# Color Palette
SDR_BG = "#121212"    # Deep Charcoal
SDR_CYAN = "#00f0ff"  # Neon Cyan
SDR_GRID = "#2a2a2a"  # Faint Grid

class RadComVisualiser:
    def __init__(self):
        # Apply dark background style
        plt.style.use('dark_background')
        self.fig, self.ax = plt.subplots(figsize=(8.5, 8), facecolor=SDR_BG)
        self.ax.set_facecolor(SDR_BG)
        
        plt.subplots_adjust(bottom=0.25, left=0.30)
        
        # Styled Neon Points
        self.points, = self.ax.plot([], [], color=SDR_CYAN, marker='o', 
                                    markersize=0.5, alpha=0.3, linestyle='None')

        self.ax.set_title("SDR CONNECT IQ ANALYSER", fontsize=18, 
                          fontweight='bold', pad=25, color=SDR_CYAN, family='monospace')

        self.ax.grid(True, color=SDR_GRID, linestyle='--', linewidth=0.5)
        self.fig.canvas.manager.set_window_title('SDRconnect Simple IQ Visualisation')
        
        self.ax.set_xlabel("IN-PHASE (I)", color='gray', labelpad=10)
        self.ax.set_ylabel("QUADRATURE (Q)", color='gray', labelpad=10)
        self.ax.set_xlim(-1.1, 1.1)
        self.ax.set_ylim(-1.1, 1.1)
        
        # Metadata (VFO/Mode/BW/SR) - Styled Monospace
        self.freq_text_l = self.ax.text(0.02, 0.93, '', transform=self.ax.transAxes, 
                                        color=SDR_CYAN, family='monospace', fontsize=10, ha='left')
        
        self.freq_text_r = self.ax.text(0.98, 0.93, '', transform=self.ax.transAxes, 
                                        color=SDR_CYAN, family='monospace', fontsize=10, ha='right')
        
        self.i_buffer = np.zeros(50000); self.q_buffer = np.zeros(50000)
        self.ws_conn = None
        self.vfo_freq = 0
        self.center_freq = 0
        self.sample_rate = 1000000
        self.current_bw = 0
        self.current_mode = "None"
        
        # Logarithmic Scale Config
        self.gain_min = 50
        self.gain_max = 32768
        self.iq_scale_val = 0.45 # Slider position (0.0 to 1.0)
        
        self.last_move_time = 0
        self.last_vfo_change = 0
        self.needs_final_snap = False
        self.move_cooldown = 1.5 

        # UI: Normalization Slider (Logarithmic)
        ax_zoom = plt.axes([0.3, 0.08, 0.5, 0.03], facecolor=SDR_GRID)
        self.s_zoom = Slider(ax=ax_zoom, label='GAIN ', valmin=0.0, 
                             valmax=1.0, valinit=self.iq_scale_val, color=SDR_CYAN)
        self.s_zoom.label.set_color('gray')
        self.s_zoom.on_changed(self.update_normalization)

        # UI: Mode Buttons (Styled)
        self.btns = []
        modes = [
            ("BC FM",   500000, 192000, "WFM"),
            ("NFM",      62500, 12500,  "NFM"),
            ("BC AM",    62500, 10000,  "AM"),
            ("Air AM",   62500, 8500,   "AM")
        ]
        
        for i, (label, sr, bw, mode) in enumerate(modes):
            ax_btn = plt.axes([0.02, 0.7 - (i*0.08), 0.12, 0.06], facecolor=SDR_GRID)
            btn = Button(ax_btn, label, color=SDR_GRID, hovercolor='#333333')
            btn.label.set_color(SDR_CYAN)
            btn.label.set_weight('bold')
            btn.on_clicked(lambda event, s=sr, b=bw, m=mode: self.set_hardware_mode(s, b, m))
            self.btns.append(btn)

    def update_normalization(self, val):
        self.iq_scale_val = val

    def set_hardware_mode(self, sr, bw, mode):
        if self.ws_conn:
            async def sequence():
                await self.ws_conn.send(json.dumps({"event_type": "set_property", "property": "demodulator", "value": mode}))
                await asyncio.sleep(0.2)
                await self.ws_conn.send(json.dumps({"event_type": "set_property", "property": "filter_bandwidth", "value": str(bw)}))
                await self.ws_conn.send(json.dumps({"event_type": "set_property", "property": "device_sample_rate", "value": str(sr)}))
                await asyncio.sleep(0.3)
                await self.ws_conn.send(json.dumps({"event_type": "set_property", "property": "filter_bandwidth", "value": str(bw)}))
            asyncio.run_coroutine_threadsafe(sequence(), self.loop)

    async def connect_and_stream(self, loop):
        self.loop = loop
        try:
            async with websockets.connect(HOST, max_size=None) as ws:
                self.ws_conn = ws
                await ws.send(json.dumps({"event_type": "iq_stream_enable", "property": "", "value": "true"}))
                await ws.send(json.dumps({"event_type": "device_stream_enable", "property": "", "value": "true"}))
                
                sync_props = ["device_sample_rate", "filter_bandwidth", "device_vfo_frequency", "device_center_frequency", "demodulator"]
                for p in sync_props:
                    await ws.send(json.dumps({"event_type": "get_property", "property": p, "value": ""}))

                while True:
                    now = time.time()
                    if self.needs_final_snap and (now - self.last_vfo_change) > 3.0:
                        if abs(self.center_freq - self.vfo_freq) > 10:
                            await ws.send(json.dumps({"event_type": "set_property", "property": "device_center_frequency", "value": str(self.vfo_freq)}))
                            await ws.send(json.dumps({"event_type": "set_property", "property": "device_vfo_frequency", "value": str(self.vfo_freq)}))
                            self.center_freq = self.vfo_freq
                        self.needs_final_snap = False
                        self.last_move_time = now

                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=0.01)
                    except asyncio.TimeoutError:
                        continue

                    if isinstance(msg, str):
                        data = json.loads(msg)
                        prop, val = data.get("property"), data.get("value")
                        if prop == "device_vfo_frequency":
                            new_vfo = int(float(val))
                            if abs(new_vfo - self.vfo_freq) > 10:
                                self.vfo_freq, self.last_vfo_change, self.needs_final_snap = new_vfo, now, True
                            if abs(self.vfo_freq - self.center_freq) > int(self.sample_rate * 0.3):
                                if (now - self.last_move_time) > self.move_cooldown:
                                    self.last_move_time, self.center_freq = now, self.vfo_freq
                                    await ws.send(json.dumps({"event_type": "set_property", "property": "device_center_frequency", "value": str(self.vfo_freq)}))
                        elif prop == "device_center_frequency": self.center_freq = int(float(val))
                        elif prop == "device_sample_rate": self.sample_rate = int(float(val))
                        elif prop == "filter_bandwidth": self.current_bw = int(float(val))
                        elif prop == "demodulator": self.current_mode = str(val)

                    elif isinstance(msg, bytes):
                        m_type = int.from_bytes(msg[:2], byteorder='little')
                        if m_type in [2, 5]:
                            raw = np.frombuffer(msg[2:], dtype='<i2')
                            
                            # Logarithmic Gain Logic
                            gain = self.gain_min * (self.gain_max / self.gain_min) ** self.iq_scale_val
                            i = raw[0::2].astype(np.float32) / gain
                            q = raw[1::2].astype(np.float32) / gain
                            
                            offset = self.vfo_freq - self.center_freq
                            if abs(offset) > 5:
                                n = np.arange(len(i))
                                mix = np.exp(-1j * 2 * np.pi * offset / self.sample_rate * n)
                                iq_c = (i + 1j * q) * mix
                                i, q = iq_c.real, iq_c.imag

                            self.i_buffer, self.q_buffer = i[:50000], q[:50000]

        except Exception as e: print(f"Error: {e}")

    def update_plot(self, frame):
        self.points.set_data(self.i_buffer, self.q_buffer)
        self.freq_text_l.set_text(f"VFO: {self.vfo_freq:,} Hz\nMODE: {self.current_mode}")
        self.freq_text_r.set_text(f"BW: {self.current_bw:,} Hz\nSR: {self.sample_rate:,} Hz")
        return self.points, self.freq_text_l, self.freq_text_r

if __name__ == "__main__":
    plotter = RadComVisualiser()
    new_loop = asyncio.new_event_loop()
    threading.Thread(target=lambda: (asyncio.set_event_loop(new_loop), 
                     new_loop.run_until_complete(plotter.connect_and_stream(new_loop))), daemon=True).start()
    ani = FuncAnimation(plotter.fig, plotter.update_plot, interval=30, blit=True, cache_frame_data=False)
    plt.show()

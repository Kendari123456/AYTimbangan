"""
Software Timbangan TPS - pembacaan indikator CAS + tiket + laporan
Jalankan:  pip install pyserial openpyxl   lalu   python timbangan.py
Letakkan logo.jpg di folder yang sama (opsional) agar tampil di tiket.
"""
import os, re, json, sqlite3, threading, time, tempfile, webbrowser, csv, base64
from datetime import datetime, date
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    serial = None

import sys
if getattr(sys, "frozen", False):          # saat dijalankan sebagai .exe
    BASE = os.path.dirname(sys.executable)
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE, "timbangan.db")
CFG_FILE = os.path.join(BASE, "config.json")
LOGO_FILE = next((os.path.join(BASE, n) for n in ("logo.png", "logo.jpg", "logo.jpeg")
                  if os.path.exists(os.path.join(BASE, n))), "")
NAMA_PERUSAHAAN = "TPS"          # ubah sesuai nama perusahaan
ALAMAT = "Alamat perusahaan Anda"

# ---------------------------------------------------------------- parser CAS
NUM = re.compile(r"[-+]?\d+(?:\.\d+)?")

def parse_cas(line: str):
    """Contoh baris: 'ST,GS,  12340kg' atau 'ST   12340kg'.
    Return (berat_float, stabil_bool) atau None."""
    s = line.strip()
    if not s:
        return None
    up = s.upper()
    stabil = "US" not in up.replace("KG", "")   # 'US' = tidak stabil
    m = NUM.findall(s)
    if not m:
        return None
    try:
        return float(m[0]), stabil
    except ValueError:
        return None

# ---------------------------------------------------------------- pembaca serial
class ScaleReader(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.weight = 0.0
        self.stable = False
        self.connected = False
        self.last_update = 0
        self.status = "Belum terhubung"
        self.cfg = {}
        self.simulate = False
        self._stop = threading.Event()
        self._reconnect = threading.Event()

    def configure(self, cfg, simulate=False):
        self.cfg, self.simulate = cfg, simulate
        self._reconnect.set()

    def run(self):
        ser = None
        while not self._stop.is_set():
            if self._reconnect.is_set():
                self._reconnect.clear()
                if ser:
                    try: ser.close()
                    except Exception: pass
                    ser = None
                self.connected = False
            if self.simulate:
                self.status = "MODE SIMULASI"
                self.connected = True
                self.weight = float(self.cfg.get("sim_weight", 0))
                self.stable = True
                self.last_update = time.time()
                time.sleep(0.2)
                continue
            if ser is None:
                if serial is None or not self.cfg.get("port"):
                    self.status = "Pilih port / install pyserial"
                    time.sleep(0.5); continue
                try:
                    ser = serial.Serial(
                        self.cfg["port"], int(self.cfg.get("baud", 9600)),
                        bytesize=int(self.cfg.get("data", 8)),
                        parity=self.cfg.get("parity", "N"),
                        stopbits=float(self.cfg.get("stop", 1)), timeout=1)
                    self.connected = True
                    self.status = f"Terhubung {self.cfg['port']}"
                except Exception as e:
                    self.connected = False
                    self.status = f"Gagal buka port: {e}"
                    time.sleep(2); continue
            try:
                raw = ser.readline()
                if raw:
                    r = parse_cas(raw.decode("ascii", errors="ignore"))
                    if r:
                        self.weight, self.stable = r
                        self.last_update = time.time()
            except Exception as e:
                self.status = f"Error baca: {e}"
                self.connected = False
                try: ser.close()
                except Exception: pass
                ser = None
                time.sleep(1)

    def alive(self):
        return self.connected and (time.time() - self.last_update) < 3

# ---------------------------------------------------------------- database
def db():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS tiket(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        no_tiket TEXT UNIQUE, plat TEXT, sopir TEXT, barang TEXT,
        pelanggan TEXT, jenis TEXT,
        berat1 REAL, waktu1 TEXT, berat2 REAL, waktu2 TEXT,
        bruto REAL, tara REAL, netto REAL, status TEXT, catatan TEXT)""")
    return con

def no_tiket_baru(con):
    pref = datetime.now().strftime("%y%m%d")
    n = con.execute("SELECT COUNT(*) FROM tiket WHERE no_tiket LIKE ?", (pref + "%",)).fetchone()[0]
    return f"{pref}{n+1:04d}"

def fmt(x):
    return "" if x is None else f"{x:,.0f}".replace(",", ".")

# ---------------------------------------------------------------- cetak
def logo_data_uri():
    if LOGO_FILE and os.path.exists(LOGO_FILE):
        mime = "image/png" if LOGO_FILE.lower().endswith(".png") else "image/jpeg"
        with open(LOGO_FILE, "rb") as f:
            return f"data:{mime};base64," + base64.b64encode(f.read()).decode()
    return ""

def cetak_tiket(row):
    logo = logo_data_uri()
    html = f"""<html><head><meta charset="utf-8"><title>Tiket {row['no_tiket']}</title>
<style>body{{font-family:Arial;font-size:13px;width:340px;margin:10px}}
h3,p{{margin:2px;text-align:center}}td{{padding:2px 4px}}table{{width:100%}}
.big{{font-size:16px;font-weight:bold}}hr{{border:1px dashed #000}}</style></head><body>
{'<p><img src="'+logo+'" height="50"></p>' if logo else ''}
<h3>{NAMA_PERUSAHAAN}</h3><p>{ALAMAT}</p><hr>
<h3>TIKET TIMBANG</h3>
<table>
<tr><td>No. Tiket</td><td>: {row['no_tiket']}</td></tr>
<tr><td>No. Polisi</td><td>: {row['plat']}</td></tr>
<tr><td>Sopir</td><td>: {row['sopir'] or ''}</td></tr>
<tr><td>Barang</td><td>: {row['barang'] or ''}</td></tr>
<tr><td>Pelanggan</td><td>: {row['pelanggan'] or ''}</td></tr>
<tr><td>Jenis</td><td>: {row['jenis']}</td></tr><tr><td colspan=2><hr></td></tr>
<tr><td>Timbang 1</td><td>: {fmt(row['berat1'])} kg &nbsp;{row['waktu1'] or ''}</td></tr>
<tr><td>Timbang 2</td><td>: {fmt(row['berat2'])} kg &nbsp;{row['waktu2'] or ''}</td></tr>
<tr><td colspan=2><hr></td></tr>
<tr><td>Bruto</td><td>: {fmt(row['bruto'])} kg</td></tr>
<tr><td>Tara</td><td>: {fmt(row['tara'])} kg</td></tr>
<tr><td class="big">NETTO</td><td class="big">: {fmt(row['netto'])} kg</td></tr></table>
<br><table><tr><td align=center>Sopir<br><br><br>(__________)</td>
<td align=center>Petugas<br><br><br>(__________)</td></tr></table>
<script>window.onload=function(){{window.print()}}</script></body></html>"""
    p = os.path.join(tempfile.gettempdir(), f"tiket_{row['no_tiket']}.html")
    with open(p, "w", encoding="utf-8") as f: f.write(html)
    webbrowser.open("file://" + p)

def cetak_laporan(rows, judul):
    tot = sum((r["netto"] or 0) for r in rows)
    body = "".join(
        f"<tr><td>{r['no_tiket']}</td><td>{r['waktu1'] or ''}</td><td>{r['plat']}</td>"
        f"<td>{r['barang'] or ''}</td><td>{r['pelanggan'] or ''}</td><td>{r['jenis']}</td>"
        f"<td align=right>{fmt(r['bruto'])}</td><td align=right>{fmt(r['tara'])}</td>"
        f"<td align=right>{fmt(r['netto'])}</td></tr>" for r in rows)
    html = f"""<html><head><meta charset="utf-8"><style>body{{font-family:Arial;font-size:12px}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #444;padding:3px}}
th{{background:#ddd}}</style></head><body>
<h2>{NAMA_PERUSAHAAN} - LAPORAN PENIMBANGAN</h2><p>{judul}</p>
<table><tr><th>No Tiket</th><th>Waktu</th><th>No Polisi</th><th>Barang</th><th>Pelanggan</th>
<th>Jenis</th><th>Bruto</th><th>Tara</th><th>Netto</th></tr>{body}
<tr><th colspan=8 align=right>TOTAL NETTO (kg)</th><th align=right>{fmt(tot)}</th></tr></table>
<p>Jumlah transaksi: {len(rows)}</p>
<script>window.onload=function(){{window.print()}}</script></body></html>"""
    p = os.path.join(tempfile.gettempdir(), "laporan_timbang.html")
    with open(p, "w", encoding="utf-8") as f: f.write(html)
    webbrowser.open("file://" + p)

# ---------------------------------------------------------------- aplikasi
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Software Timbangan {NAMA_PERUSAHAAN}")
        self.geometry("1100x700")
        self.cfg = {"port": "", "baud": 9600, "data": 8, "parity": "N", "stop": 1, "sim_weight": 0}
        if os.path.exists(CFG_FILE):
            try: self.cfg.update(json.load(open(CFG_FILE)))
            except Exception: pass
        self.reader = ScaleReader()
        self.reader.start()
        self.sim_var = tk.BooleanVar(value=False)
        self.reader.configure(self.cfg)
        self.selected_id = None
        self.build_ui()
        self.refresh_pending()
        self.refresh_report()
        self.after(200, self.tick)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------- UI
    def build_ui(self):
        top = tk.Frame(self, bg="black"); top.pack(fill="x")
        self.lbl_w = tk.Label(top, text="0 kg", font=("Consolas", 52, "bold"),
                              fg="#00ff66", bg="black")
        self.lbl_w.pack(side="left", padx=20, pady=5)
        right = tk.Frame(top, bg="black"); right.pack(side="right", padx=20)
        self.lbl_st = tk.Label(right, text="", font=("Arial", 14, "bold"), fg="white", bg="black")
        self.lbl_st.pack(anchor="e")
        self.lbl_conn = tk.Label(right, text="", font=("Arial", 10), fg="#aaa", bg="black")
        self.lbl_conn.pack(anchor="e")
        ttk.Button(right, text="Pengaturan Port", command=self.dlg_port).pack(anchor="e", pady=3)

        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.tab1 = ttk.Frame(nb); self.tab2 = ttk.Frame(nb)
        nb.add(self.tab1, text="  Penimbangan  "); nb.add(self.tab2, text="  Laporan  ")
        self.build_tab1(); self.build_tab2()

    def build_tab1(self):
        f = ttk.LabelFrame(self.tab1, text="Data Kendaraan"); f.pack(fill="x", padx=6, pady=6)
        self.v = {k: tk.StringVar() for k in ("plat", "sopir", "barang", "pelanggan", "catatan")}
        self.v_jenis = tk.StringVar(value="Masuk")
        labels = [("No. Polisi", "plat"), ("Sopir", "sopir"), ("Barang", "barang"),
                  ("Pelanggan/Supplier", "pelanggan"), ("Catatan", "catatan")]
        for i, (t, k) in enumerate(labels):
            ttk.Label(f, text=t).grid(row=i // 2, column=(i % 2) * 2, sticky="e", padx=4, pady=4)
            ttk.Entry(f, textvariable=self.v[k], width=32).grid(row=i // 2, column=(i % 2) * 2 + 1, padx=4)
        ttk.Label(f, text="Jenis").grid(row=2, column=2, sticky="e")
        ttk.Combobox(f, textvariable=self.v_jenis, values=["Masuk", "Keluar"], width=10,
                     state="readonly").grid(row=2, column=3, sticky="w", padx=4)
        bf = ttk.Frame(self.tab1); bf.pack(fill="x", padx=6)
        ttk.Button(bf, text="TIMBANG 1 (Simpan Berat Pertama)", command=self.timbang1).pack(side="left", padx=4, pady=4)
        ttk.Button(bf, text="TIMBANG 2 (Selesaikan Tiket Terpilih)", command=self.timbang2).pack(side="left", padx=4)
        ttk.Button(bf, text="Batalkan Tiket", command=self.batal).pack(side="left", padx=4)
        ttk.Button(bf, text="Bersihkan Form", command=self.clear_form).pack(side="left", padx=4)
        ttk.Label(self.tab1, text="Kendaraan yang menunggu timbang ke-2 (pilih lalu klik TIMBANG 2):").pack(anchor="w", padx=8, pady=(8, 0))
        cols = ("no_tiket", "plat", "barang", "pelanggan", "jenis", "berat1", "waktu1")
        self.tv_pend = ttk.Treeview(self.tab1, columns=cols, show="headings", height=10)
        for c, w in zip(cols, (110, 110, 150, 180, 70, 90, 150)):
            self.tv_pend.heading(c, text=c.replace("_", " ").title()); self.tv_pend.column(c, width=w)
        self.tv_pend.pack(fill="both", expand=True, padx=6, pady=6)
        self.tv_pend.bind("<<TreeviewSelect>>", self.on_select_pending)

    def build_tab2(self):
        f = ttk.Frame(self.tab2); f.pack(fill="x", padx=6, pady=6)
        today = date.today().isoformat()
        self.d1 = tk.StringVar(value=today); self.d2 = tk.StringVar(value=today)
        self.q = tk.StringVar()
        ttk.Label(f, text="Dari (YYYY-MM-DD)").pack(side="left")
        ttk.Entry(f, textvariable=self.d1, width=12).pack(side="left", padx=4)
        ttk.Label(f, text="Sampai").pack(side="left")
        ttk.Entry(f, textvariable=self.d2, width=12).pack(side="left", padx=4)
        ttk.Label(f, text="Cari (plat/barang/pelanggan)").pack(side="left", padx=(10, 0))
        ttk.Entry(f, textvariable=self.q, width=20).pack(side="left", padx=4)
        ttk.Button(f, text="Tampilkan", command=self.refresh_report).pack(side="left", padx=4)
        ttk.Button(f, text="Export Excel", command=self.export_excel).pack(side="left", padx=4)
        ttk.Button(f, text="Cetak Laporan", command=self.print_report).pack(side="left", padx=4)
        ttk.Button(f, text="Cetak Ulang Tiket", command=self.reprint).pack(side="left", padx=4)
        cols = ("no_tiket", "waktu1", "plat", "sopir", "barang", "pelanggan", "jenis",
                "bruto", "tara", "netto", "status")
        self.tv_rep = ttk.Treeview(self.tab2, columns=cols, show="headings")
        for c in cols:
            self.tv_rep.heading(c, text=c.replace("_", " ").title())
            self.tv_rep.column(c, width=95, anchor="e" if c in ("bruto", "tara", "netto") else "w")
        self.tv_rep.pack(fill="both", expand=True, padx=6, pady=6)
        self.lbl_tot = ttk.Label(self.tab2, text="", font=("Arial", 11, "bold"))
        self.lbl_tot.pack(anchor="e", padx=10, pady=4)

    # ---------- loop tampilan
    def tick(self):
        r = self.reader
        if r.alive():
            self.lbl_w.config(text=f"{r.weight:,.0f} kg".replace(",", "."))
            self.lbl_st.config(text="STABIL" if r.stable else "TIDAK STABIL",
                               fg="#00ff66" if r.stable else "#ffaa00")
        else:
            self.lbl_w.config(text="--- kg")
            self.lbl_st.config(text="TIDAK ADA DATA", fg="#ff4444")
        self.lbl_conn.config(text=r.status)
        self.after(200, self.tick)

    def ambil_berat(self):
        r = self.reader
        if not r.alive():
            messagebox.showerror("Timbangan", "Tidak ada data dari timbangan."); return None
        if not r.stable:
            messagebox.showwarning("Timbangan", "Berat belum stabil, tunggu sebentar."); return None
        if r.weight <= 0:
            messagebox.showwarning("Timbangan", "Berat 0 / tidak valid."); return None
        return r.weight

    # ---------- proses timbang
    def timbang1(self):
        plat = self.v["plat"].get().strip().upper()
        if not plat:
            messagebox.showwarning("Data", "No. Polisi wajib diisi."); return
        w = self.ambil_berat()
        if w is None: return
        con = db()
        nt = no_tiket_baru(con)
        con.execute("""INSERT INTO tiket(no_tiket,plat,sopir,barang,pelanggan,jenis,berat1,waktu1,status,catatan)
                       VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (nt, plat, self.v["sopir"].get(), self.v["barang"].get(), self.v["pelanggan"].get(),
                     self.v_jenis.get(), w, datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                     "OPEN", self.v["catatan"].get()))
        con.commit(); con.close()
        messagebox.showinfo("Timbang 1", f"Tiket {nt} tersimpan.\nBerat 1: {fmt(w)} kg")
        self.clear_form(); self.refresh_pending(); self.refresh_report()

    def timbang2(self):
        if not self.selected_id:
            messagebox.showwarning("Pilih", "Pilih kendaraan dari daftar terlebih dahulu."); return
        w = self.ambil_berat()
        if w is None: return
        con = db()
        row = con.execute("SELECT * FROM tiket WHERE id=?", (self.selected_id,)).fetchone()
        bruto, tara = max(row["berat1"], w), min(row["berat1"], w)
        con.execute("""UPDATE tiket SET berat2=?,waktu2=?,bruto=?,tara=?,netto=?,status='SELESAI'
                       WHERE id=?""",
                    (w, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), bruto, tara, bruto - tara, self.selected_id))
        con.commit()
        row = con.execute("SELECT * FROM tiket WHERE id=?", (self.selected_id,)).fetchone()
        con.close()
        self.selected_id = None
        self.refresh_pending(); self.refresh_report()
        if messagebox.askyesno("Selesai", f"Netto: {fmt(row['netto'])} kg\nCetak tiket?"):
            cetak_tiket(row)

    def batal(self):
        if not self.selected_id: return
        if messagebox.askyesno("Batal", "Batalkan tiket terpilih?"):
            con = db(); con.execute("UPDATE tiket SET status='BATAL' WHERE id=?", (self.selected_id,))
            con.commit(); con.close()
            self.selected_id = None; self.refresh_pending(); self.refresh_report()

    def clear_form(self):
        for k in self.v: self.v[k].set("")

    def on_select_pending(self, _):
        sel = self.tv_pend.selection()
        self.selected_id = int(sel[0]) if sel else None

    # ---------- data
    def refresh_pending(self):
        self.tv_pend.delete(*self.tv_pend.get_children())
        con = db()
        for r in con.execute("SELECT * FROM tiket WHERE status='OPEN' ORDER BY id DESC"):
            self.tv_pend.insert("", "end", iid=str(r["id"]),
                values=(r["no_tiket"], r["plat"], r["barang"], r["pelanggan"], r["jenis"],
                        fmt(r["berat1"]), r["waktu1"]))
        con.close()

    def query_report(self):
        like = f"%{self.q.get().strip()}%"
        con = db()
        rows = con.execute("""SELECT * FROM tiket WHERE date(waktu1) BETWEEN ? AND ?
            AND status!='BATAL' AND (plat LIKE ? OR barang LIKE ? OR pelanggan LIKE ? OR no_tiket LIKE ?)
            ORDER BY id""", (self.d1.get(), self.d2.get(), like, like, like, like)).fetchall()
        con.close()
        return rows

    def refresh_report(self):
        self.tv_rep.delete(*self.tv_rep.get_children())
        rows = self.query_report()
        for r in rows:
            self.tv_rep.insert("", "end", iid=str(r["id"]), values=(
                r["no_tiket"], r["waktu1"], r["plat"], r["sopir"], r["barang"], r["pelanggan"],
                r["jenis"], fmt(r["bruto"]), fmt(r["tara"]), fmt(r["netto"]), r["status"]))
        tot = sum((r["netto"] or 0) for r in rows)
        self.lbl_tot.config(text=f"Transaksi: {len(rows)}    Total Netto: {fmt(tot)} kg")

    def export_excel(self):
        rows = self.query_report()
        if not rows:
            messagebox.showinfo("Export", "Tidak ada data."); return
        head = ["No Tiket", "Waktu 1", "Waktu 2", "No Polisi", "Sopir", "Barang", "Pelanggan",
                "Jenis", "Berat 1", "Berat 2", "Bruto", "Tara", "Netto", "Status"]
        data = [[r["no_tiket"], r["waktu1"], r["waktu2"], r["plat"], r["sopir"], r["barang"],
                 r["pelanggan"], r["jenis"], r["berat1"], r["berat2"], r["bruto"], r["tara"],
                 r["netto"], r["status"]] for r in rows]
        try:
            import openpyxl
            from openpyxl.styles import Font
            path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                                initialfile=f"laporan_{self.d1.get()}_{self.d2.get()}.xlsx")
            if not path: return
            wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Laporan"
            ws.append(head)
            for c in ws[1]: c.font = Font(bold=True)
            for d in data: ws.append(d)
            n = len(data) + 1
            ws.append([""] * 12 + ["TOTAL", f"=SUM(M2:M{n})"])
            for col in "ABCDEFGHIJKLMN": ws.column_dimensions[col].width = 16
            wb.save(path)
        except ImportError:
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
            if not path: return
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f); w.writerow(head); w.writerows(data)
        messagebox.showinfo("Export", f"Tersimpan:\n{path}")

    def print_report(self):
        cetak_laporan(self.query_report(), f"Periode {self.d1.get()} s/d {self.d2.get()}")

    def reprint(self):
        sel = self.tv_rep.selection()
        if not sel: messagebox.showinfo("Pilih", "Pilih satu baris laporan."); return
        con = db(); row = con.execute("SELECT * FROM tiket WHERE id=?", (sel[0],)).fetchone(); con.close()
        cetak_tiket(row)

    # ---------- pengaturan port
    def dlg_port(self):
        d = tk.Toplevel(self); d.title("Pengaturan Port Timbangan"); d.grab_set()
        ports = [p.device for p in serial.tools.list_ports.comports()] if serial else []
        vars_ = {"port": tk.StringVar(value=self.cfg["port"]), "baud": tk.StringVar(value=str(self.cfg["baud"])),
                 "data": tk.StringVar(value=str(self.cfg["data"])), "parity": tk.StringVar(value=self.cfg["parity"]),
                 "stop": tk.StringVar(value=str(self.cfg["stop"]))}
        opts = {"port": ports, "baud": ["1200", "2400", "4800", "9600", "19200", "38400"],
                "data": ["7", "8"], "parity": ["N", "E", "O"], "stop": ["1", "2"]}
        for i, (k, v) in enumerate(vars_.items()):
            ttk.Label(d, text=k.title()).grid(row=i, column=0, padx=8, pady=4, sticky="e")
            ttk.Combobox(d, textvariable=v, values=opts[k], width=14).grid(row=i, column=1, padx=8)
        sim = tk.StringVar(value=str(self.cfg.get("sim_weight", 0)))
        ttk.Checkbutton(d, text="Mode simulasi (tanpa timbangan)", variable=self.sim_var).grid(row=6, column=0, columnspan=2)
        ttk.Label(d, text="Berat simulasi (kg)").grid(row=7, column=0, sticky="e")
        ttk.Entry(d, textvariable=sim, width=16).grid(row=7, column=1)
        def ok():
            for k, v in vars_.items():
                self.cfg[k] = v.get()
            try: self.cfg["sim_weight"] = float(sim.get())
            except ValueError: self.cfg["sim_weight"] = 0
            json.dump(self.cfg, open(CFG_FILE, "w"))
            self.reader.configure(self.cfg, self.sim_var.get()); d.destroy()
        ttk.Button(d, text="Simpan & Hubungkan", command=ok).grid(row=8, column=0, columnspan=2, pady=10)

    def on_close(self):
        self.reader._stop.set(); self.destroy()

if __name__ == "__main__":
    App().mainloop()

"""
canes_finance_premium.py
Premium Tkinter finance app with animated dashboard and carousel of graphs.

Credenciais default:
  usuário: admin
  senha: 123
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
from datetime import datetime
import csv, os, math
from functools import partial
import threading
import sys

# matplotlib for embedded charts
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg # type: ignore
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

# ---------------------------
# Database helpers
# ---------------------------
DB_NAME = "canes_finance.db"

def db_connect():
    return sqlite3.connect(DB_NAME)

def criar_banco():
    con = db_connect()
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            senha TEXT NOT NULL,
            tipo TEXT NOT NULL CHECK(tipo IN ('admin','cliente'))
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS movimentacoes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT NOT NULL,
            descricao TEXT NOT NULL,
            valor REAL NOT NULL,
            tipo TEXT NOT NULL CHECK(tipo IN ('entrada','saida')),
            user_id INTEGER
        )
    """)
    # default admin
    cur.execute("INSERT OR IGNORE INTO usuarios(id, nome, senha, tipo) VALUES(1,'admin','123','admin')")
    con.commit()
    con.close()

def autenticar(nome, senha):
    con = db_connect()
    cur = con.cursor()
    cur.execute("SELECT id, nome, tipo FROM usuarios WHERE nome=? AND senha=?", (nome, senha))
    row = cur.fetchone()
    con.close()
    if row:
        return {"id": row[0], "nome": row[1], "tipo": row[2]}
    return None

def inserir_mov(desc, valor, tipo, user_id):
    v = float(valor)
    con = db_connect()
    cur = con.cursor()
    cur.execute(
        "INSERT INTO movimentacoes(data, descricao, valor, tipo, user_id) VALUES(?,?,?,?,?)",
        (datetime.now().isoformat(timespec="seconds"), desc, v, tipo, user_id)
    )
    con.commit()
    con.close()

def listar_movs(order_desc=True):
    con = db_connect()
    cur = con.cursor()
    order = "DESC" if order_desc else "ASC"
    cur.execute(f"SELECT id, data, descricao, valor, tipo FROM movimentacoes ORDER BY datetime(data) {order}")
    rows = cur.fetchall()
    con.close()
    return rows

def resumo_totais():
    con = db_connect()
    cur = con.cursor()
    cur.execute("SELECT COALESCE(SUM(valor),0) FROM movimentacoes WHERE tipo='entrada'")
    entradas = cur.fetchone()[0] or 0
    cur.execute("SELECT COALESCE(SUM(valor),0) FROM movimentacoes WHERE tipo='saida'")
    saidas = cur.fetchone()[0] or 0
    con.close()
    return entradas, saidas

def excluir_mov(mov_id):
    con = db_connect()
    cur = con.cursor()
    cur.execute("DELETE FROM movimentacoes WHERE id=?", (mov_id,))
    con.commit()
    con.close()

# ---------------------------
# Visual utilities & palette
# ---------------------------
PALETTE = {
    "bg_top": "#191D52",        # deep navy (top of gradient)
    "bg_bottom": "#072f28",     # teal-ish (bottom of gradient)
    "card": "#0ea5a4",          # teal card
    "accent": "#f6c85f",        # gold accent
    "success": "#2bb673",       # green for entradas
    "danger": "#ef5350",        # red for saidas
    "muted": "#9fb0bf",
    "white": "#ffffff",
    "panel": "#281e80"
}

def currency_br_real(v: float) -> str:
    # Format like: R$ 1.234.567,89
    s = f"{v:,.2f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"

# Rounded rectangle helper for Canvas
def _rounded_rect(canvas, x1, y1, x2, y2, r=12, **kwargs):
    points = [
        x1+r, y1,
        x1+r, y1,
        x2-r, y1,
        x2-r, y1,
        x2, y1,
        x2, y1+r,
        x2, y1+r,
        x2, y2-r,
        x2, y2-r,
        x2, y2,
        x2-r, y2,
        x2-r, y2,
        x1+r, y2,
        x1+r, y2,
        x1, y2,
        x1, y2-r,
        x1, y2-r,
        x1, y1+r,
        x1, y1+r,
        x1, y1
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)

# ---------------------------
# Animated container for slide transitions
# ---------------------------
class AnimatedContainer(tk.Frame):
    def __init__(self, master, **kwargs):
        super().__init__(master, bg=PALETTE["panel"], **kwargs)
        self.place(relx=0, rely=0.12, relwidth=1, relheight=0.88)  # below header
        self.active = None
        self.animating = False

    def slide_to(self, new_frame, direction="left"):
        if self.animating:
            # immediate replace if animating
            if self.active:
                self.active.place_forget()
            new_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
            self.active = new_frame
            return

        self.animating = True
        width = self.winfo_width() or self.master.winfo_width() or 1000
        if not self.active:
            new_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
            self.active = new_frame
            self.animating = False
            return

        if direction == "left":
            # new comes from right to center, old goes left
            new_frame.place(relx=1, rely=0, relwidth=1, relheight=1)
            old = self.active
            step = 0.03
            def anim(pos_new=1.0):
                pos_new -= step
                pos_old = pos_new - 1.0
                old.place(relx=pos_old, rely=0, relwidth=1, relheight=1)
                new_frame.place(relx=pos_new, rely=0, relwidth=1, relheight=1)
                if pos_new <= 0:
                    new_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
                    old.place_forget()
                    self.active = new_frame
                    self.animating = False
                    return
                self.after(12, anim, pos_new)
            anim()
        else:
            # direction right: new comes from left
            new_frame.place(relx=-1, rely=0, relwidth=1, relheight=1)
            old = self.active
            step = 0.03
            def anim(pos_new=-1.0):
                pos_new += step
                pos_old = pos_new + 1.0
                old.place(relx=pos_old, rely=0, relwidth=1, relheight=1)
                new_frame.place(relx=pos_new, rely=0, relwidth=1, relheight=1)
                if pos_new >= 0:
                    new_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
                    old.place_forget()
                    self.active = new_frame
                    self.animating = False
                    return
                self.after(12, anim, pos_new)
            anim()

# ---------------------------
# Main Application
# ---------------------------
class CanesApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Canes Solutions - Financeiro (Premium)")
        self.geometry("1100x720")
        self.minsize(980, 620)
        self.configure(bg=PALETTE["bg_top"])
        self.current_user = None

        criar_banco()

        # top header (logo + title)
        self._build_top()

        # main container where pages animate
        self.container = AnimatedContainer(self)

        # start with login
        self.show_login()

    # ---------------------------
    # Top bar with gradient logo
    # ---------------------------
    def _draw_gradient_bg(self, canvas, w, h, top_color, bottom_color):
        # vertical gradient by rectangles (simple)
        r1 = self.winfo_rgb(top_color)
        r2 = self.winfo_rgb(bottom_color)
        r_steps = 80
        for i in range(r_steps):
            ratio = i / (r_steps - 1)
            nr = int(r1[0] + (r2[0] - r1[0]) * ratio) // 256
            ng = int(r1[1] + (r2[1] - r1[1]) * ratio) // 256
            nb = int(r1[2] + (r2[2] - r1[2]) * ratio) // 256
            color = f"#{nr:02x}{ng:02x}{nb:02x}"
            y1 = int((i / r_steps) * h)
            y2 = int(((i+1) / r_steps) * h)
            canvas.create_rectangle(0, y1, w, y2, outline=color, fill=color)

    def _build_top(self):
        header_h = 92
        header = tk.Canvas(self, height=header_h, highlightthickness=0)
        header.place(relx=0, rely=0, relwidth=1, height=header_h)
        # gradient
        self._draw_gradient_bg(header, 1200, header_h, PALETTE["bg_top"], PALETTE["bg_bottom"])

        # logo (rounded circle + C) and name
        # left side
        x_logo = 36
        y_logo = header_h // 2
        header.create_oval(x_logo-32, y_logo-32, x_logo+32, y_logo+32, fill=PALETTE["accent"], outline="")
        header.create_text(x_logo, y_logo, text="C", font=("Segoe UI", 20, "bold"), fill=PALETTE["bg_top"])
        header.create_text(120, y_logo-6, text="Canes Solutions", anchor="w", font=("Segoe UI", 16, "bold"), fill=PALETTE["white"])
        header.create_text(120, y_logo+16, text="Sistema Financeiro - Premium", anchor="w", font=("Segoe UI", 10), fill=PALETTE["muted"])

        # credential hint on right (always visible)
        header.create_text(980, y_logo-6, text="Usuário: admin", anchor="e", font=("Segoe UI", 9), fill=PALETTE["muted"])
        header.create_text(980, y_logo+14, text="Senha: 123", anchor="e", font=("Segoe UI", 9), fill=PALETTE["muted"])

    # ---------------------------
    # Helpers: hover styling
    # ---------------------------
    def make_hover(self, widget, normal_bg, hover_bg):
        def on_enter(e): widget.configure(bg=hover_bg)
        def on_leave(e): widget.configure(bg=normal_bg)
        widget.bind("<Enter>", on_enter)
        widget.bind("<Leave>", on_leave)

    # ---------------------------
    # LOGIN SCREEN
    # ---------------------------
    def show_login(self):
        frame = tk.Frame(self.container, bg=PALETTE["panel"])
        # center card
        card_w = 420
        card_h = 260
        canvas = tk.Canvas(frame, bg=PALETTE["panel"], highlightthickness=0)
        canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        # draw rounded card center
        cw = self.winfo_width() or 1100
        ch = self.winfo_height() or 720
        cx = cw/2
        cy = ch/2 - 40
        _rounded_rect(canvas, cx - card_w/2, cy - card_h/2, cx + card_w/2, cy + card_h/2, r=14, fill=PALETTE["bg_top"], outline="")
        # inputs (we'll place on top)
        box = tk.Frame(frame, bg=PALETTE["bg_top"])
        box.place(relx=0.5, rely=0.48, anchor="center", width=card_w-20, height=card_h-20)

        tk.Label(box, text="Bem-vindo ao Canes Solutions", bg=PALETTE["bg_top"], fg=PALETTE["white"], font=("Segoe UI", 14, "bold")).pack(pady=(6,8))
        tk.Label(box, text="Usuário", bg=PALETTE["bg_top"], fg=PALETTE["muted"]).pack(anchor="w", padx=6)
        ent_user = tk.Entry(box, font=("Segoe UI", 11))
        ent_user.pack(fill="x", padx=6, pady=(0,8))
        tk.Label(box, text="Senha", bg=PALETTE["bg_top"], fg=PALETTE["muted"]).pack(anchor="w", padx=6)
        ent_senha = tk.Entry(box, font=("Segoe UI", 11), show="*")
        ent_senha.pack(fill="x", padx=6, pady=(0,12))

        btn = tk.Button(box, text="Entrar", bg=PALETTE["card"], fg=PALETTE["white"], font=("Segoe UI", 11, "bold"),
                        activebackground=PALETTE["accent"], relief="flat", command=lambda: self._do_login(ent_user.get().strip(), ent_senha.get().strip()))
        btn.pack(pady=(4,2))
        self.make_hover(btn, PALETTE["card"], PALETTE["accent"])

        # demo credentials small text
        tk.Label(box, text="Credenciais demo: admin / 123", bg=PALETTE["bg_top"], fg=PALETTE["muted"], font=("Segoe UI", 9)).pack(pady=(6,0))

        self.container.slide_to(frame, direction="left")

    def _do_login(self, user, senha):
        u = autenticar(user, senha)
        if u:
            self.current_user = u
            self.show_dashboard()
        else:
            messagebox.showerror("Erro", "Usuário ou senha incorretos.")

    # ---------------------------
    # DASHBOARD
    # ---------------------------
    def show_dashboard(self):
        frame = tk.Frame(self.container, bg=PALETTE["panel"])

        # top-left column: cards and actions
        left = tk.Frame(frame, bg=PALETTE["panel"])
        left.place(relx=0.02, rely=0.02, relwidth=0.28, relheight=0.96)

        # cards (rounded on canvas)
        canvas_cards = tk.Canvas(left, bg=PALETTE["panel"], highlightthickness=0)
        canvas_cards.place(relx=0, rely=0, relwidth=1, relheight=0.36)

        # draw three rounded cards horizontally inside left
        w = left.winfo_width() or 300
        h = 200
        pad = 10
        card_w = 260
        card_h = 78

        entradas, saidas = resumo_totais()
        saldo = entradas - saidas

        # We'll place cards using Frame (for labels) and Canvas for rounded background
        def make_stat_card(parent, y_rel, title, value, color):
            card = tk.Frame(parent, bg=PALETTE["panel"])
            card.place(relx=0.02, rely=y_rel, relwidth=0.96, height=card_h)
            c = tk.Canvas(card, bg=PALETTE["panel"], highlightthickness=0)
            c.place(relx=0, rely=0, relwidth=1, relheight=1)
            # rounded rect
            _rounded_rect(c, 6, 6, 6 + card.winfo_reqwidth()*0 + 320, card_h-6, r=12, fill=color, outline="")
            # place text on top
            lbl_title = tk.Label(card, text=title, bg=color, fg=PALETTE["bg_top"], font=("Segoe UI", 10, "bold"))
            lbl_title.place(relx=0.04, rely=0.15)
            lbl_value = tk.Label(card, text=value, bg=color, fg=PALETTE["bg_top"], font=("Segoe UI", 14, "bold"))
            lbl_value.place(relx=0.04, rely=0.48)
            return card

        # values formatted
        v_saldo = currency_br_real(saldo)
        v_ent = currency_br_real(entradas)
        v_sai = currency_br_real(saidas)

        make_stat_card(left, 0.02, "Saldo Atual", v_saldo, PALETTE["card"])
        make_stat_card(left, 0.27, "Total Entradas", v_ent, PALETTE["success"])
        make_stat_card(left, 0.52, "Total Saídas", v_sai, PALETTE["danger"])

        # actions area
        actions = tk.Frame(left, bg=PALETTE["panel"])
        actions.place(relx=0.02, rely=0.72, relwidth=0.96, relheight=0.26)
        tk.Label(actions, text=f"Usuário: {self.current_user['nome'] if self.current_user else '-'}", bg=PALETTE["panel"], fg=PALETTE["muted"], font=("Segoe UI", 10)).pack(anchor="nw", pady=(6,2), padx=6)
        btn_add_in = tk.Button(actions, text="➕ Registrar Entrada", bg=PALETTE["card"], fg=PALETTE["white"], relief="flat", command=lambda: self.show_register("entrada"))
        btn_add_in.pack(fill="x", padx=8, pady=6)
        self.make_hover(btn_add_in, PALETTE["card"], PALETTE["accent"])
        btn_add_out = tk.Button(actions, text="➖ Registrar Saída", bg=PALETTE["danger"], fg=PALETTE["white"], relief="flat", command=lambda: self.show_register("saida"))
        btn_add_out.pack(fill="x", padx=8, pady=6)
        self.make_hover(btn_add_out, PALETTE["danger"], "#c94a48")
        btn_movs = tk.Button(actions, text="📋 Movimentações", bg=PALETTE["panel"], fg=PALETTE["white"], relief="flat", command=self.show_movs)
        btn_movs.pack(fill="x", padx=8, pady=6)
        self.make_hover(btn_movs, PALETTE["panel"], "#0d2930")
        btn_graphs = tk.Button(actions, text="📊 Ver Gráficos Detalhados", bg=PALETTE["panel"], fg=PALETTE["white"], relief="flat", command=lambda: self.show_graph_carousel(start=0))
        btn_graphs.pack(fill="x", padx=8, pady=(8,0))
        self.make_hover(btn_graphs, PALETTE["panel"], "#0d2930")
        btn_logout = tk.Button(actions, text="Sair", bg=PALETTE["panel"], fg=PALETTE["muted"], relief="flat", command=self.show_login)
        btn_logout.pack(side="bottom", pady=8, padx=6, anchor="w")
        self.make_hover(btn_logout, PALETTE["panel"], "#071226")

        # right big area for quick chart (small summary chart)
        right = tk.Frame(frame, bg=PALETTE["panel"])
        right.place(relx=0.32, rely=0.02, relwidth=0.66, relheight=0.96)

        # Summary header
        hdr = tk.Frame(right, bg=PALETTE["panel"])
        hdr.place(relx=0.02, rely=0.02, relwidth=0.96, height=36)
        tk.Label(hdr, text="Resumo Visual", bg=PALETTE["panel"], fg=PALETTE["white"], font=("Segoe UI", 12, "bold")).pack(side="left", padx=6)

        # small helpful legend
        tk.Label(hdr, text="• Entradas", bg=PALETTE["panel"], fg=PALETTE["success"], font=("Segoe UI", 9)).pack(side="left", padx=(12,3))
        tk.Label(hdr, text="• Saídas", bg=PALETTE["panel"], fg=PALETTE["danger"], font=("Segoe UI", 9)).pack(side="left", padx=3)
        tk.Label(hdr, text="• Saldo", bg=PALETTE["panel"], fg=PALETTE["accent"], font=("Segoe UI", 9)).pack(side="left", padx=3)

        # area for a compact dashboard chart (matplotlib)
        chart_area = tk.Frame(right, bg=PALETTE["panel"])
        chart_area.place(relx=0.02, rely=0.08, relwidth=0.96, relheight=0.88)

        # build figures
        fig = plt.Figure(figsize=(8.8,5), dpi=90)
        # we'll create a 2x2 layout: bar, line, pie, area
        ax_bar = fig.add_subplot(221)
        ax_line = fig.add_subplot(222)
        ax_pie = fig.add_subplot(223)
        ax_area = fig.add_subplot(224)
        fig.patch.set_facecolor(PALETTE["panel"])

        # prepare data
        movimentos = listar_movs(order_desc=False)  # chronological
        dates = []
        saldo_series = []
        cumulative = 0
        entradas_data = 0
        saidas_data = 0
        for _id, data, desc, valor, tipo in movimentos:
            dt = datetime.fromisoformat(data)
            dates.append(dt)
            if tipo == "entrada":
                entradas_data += valor
                cumulative += valor
            else:
                saidas_data += valor
                cumulative -= valor
            saldo_series.append(cumulative)

        # BAR: Entradas vs Saídas
        ax_bar.bar(["Entradas", "Saídas"], [entradas_data, saidas_data], color=[PALETTE["success"], PALETTE["danger"]])
        ax_bar.set_title("Entradas vs Saídas")
        ax_bar.legend(["Entradas", "Saídas"])

        # LINE: Saldo evolução
        if dates:
            ax_line.plot(dates, saldo_series, marker="o", color=PALETTE["accent"])
            ax_line.set_title("Evolução do Saldo")
            ax_line.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
            ax_line.tick_params(axis='x', rotation=30)
            ax_line.grid(alpha=0.15)
            ax_line.legend(["Saldo"])
        else:
            ax_line.text(0.5, 0.5, "Sem movimentações", horizontalalignment='center', verticalalignment='center', transform=ax_line.transAxes, color=PALETTE["muted"])
            ax_line.set_title("Evolução do Saldo")

        # PIE: proporção
        ax_pie.pie([entradas_data if entradas_data>0 else 0.001, saidas_data if saidas_data>0 else 0.001],
                   labels=["Entradas", "Saídas"], autopct=lambda p: f"{p:.1f}%" if (p>0) else "", colors=[PALETTE["success"], PALETTE["danger"]])
        ax_pie.set_title("Proporção Entradas x Saídas")

        # AREA: volume acumulado (stack-like)
        if dates:
            ax_area.fill_between(dates, saldo_series, color=PALETTE["accent"], alpha=0.4)
            ax_area.set_title("Saldo Acumulado")
            ax_area.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
            ax_area.tick_params(axis='x', rotation=30)
            ax_area.legend(["Saldo Acumulado"])
        else:
            ax_area.text(0.5, 0.5, "Sem movimentações", horizontalalignment='center', verticalalignment='center', transform=ax_area.transAxes, color=PALETTE["muted"])
            ax_area.set_title("Saldo Acumulado")

        # embed
        canvas = FigureCanvasTkAgg(fig, master=chart_area)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

        self.container.slide_to(frame, direction="left")

    # ---------------------------
    # Register entry/exit screen
    # ---------------------------
    def show_register(self, tipo="entrada"):
        frame = tk.Frame(self.container, bg=PALETTE["panel"])
        card = tk.Frame(frame, bg=PALETTE["bg_bottom"], padx=18, pady=18)
        card.place(relx=0.5, rely=0.45, anchor="center")

        titulo = "Registrar Entrada" if tipo=="entrada" else "Registrar Saída"
        tk.Label(card, text=titulo, bg=PALETTE["bg_bottom"], fg=PALETTE["white"], font=("Segoe UI", 14, "bold")).pack(pady=(0,10))
        tk.Label(card, text="Descrição", bg=PALETTE["bg_bottom"], fg=PALETTE["muted"]).pack(anchor="w")
        ent_desc = tk.Entry(card, font=("Segoe UI", 11), width=44)
        ent_desc.pack(pady=(0,8))
        tk.Label(card, text="Valor (ex: 1250.50)", bg=PALETTE["bg_bottom"], fg=PALETTE["muted"]).pack(anchor="w")
        ent_val = tk.Entry(card, font=("Segoe UI", 11), width=22)
        ent_val.pack(pady=(0,12))

        btn_save = tk.Button(card, text="Salvar", bg=PALETTE["card"], fg=PALETTE["white"], relief="flat",
                             command=lambda: self._salvar_mov(ent_desc.get().strip(), ent_val.get().strip(), tipo))
        btn_save.pack()
        self.make_hover(btn_save, PALETTE["card"], PALETTE["accent"])
        tk.Button(card, text="Voltar", bg=PALETTE["panel"], fg=PALETTE["muted"], relief="flat", command=lambda: self.show_dashboard()).pack(pady=(12,0))

        self.container.slide_to(frame, direction="left")

    def _salvar_mov(self, desc, val, tipo):
        try:
            if not desc:
                raise ValueError("Descrição vazia.")
            v = float(val.replace(",", "."))
            inserir_mov(desc, v, tipo, self.current_user["id"] if self.current_user else 1)
            messagebox.showinfo("Sucesso", "Movimentação registrada.")
            self.show_dashboard()
        except Exception as e:
            messagebox.showerror("Erro", f"Não foi possível registrar: {e}")

    # ---------------------------
    # Movimentações list
    # ---------------------------
    def show_movs(self):
        frame = tk.Frame(self.container, bg=PALETTE["panel"])
        header = tk.Frame(frame, bg=PALETTE["panel"])
        header.place(relx=0.02, rely=0.02, relwidth=0.96, height=40)
        tk.Label(header, text="Movimentações - Gerenciamento", bg=PALETTE["panel"], fg=PALETTE["white"], font=("Segoe UI", 12, "bold")).pack(side="left", padx=6)

        # treeview
        cols = ("id","data","descricao","valor","tipo")
        tree = ttk.Treeview(frame, columns=cols, show="headings", selectmode="browse")
        for c in cols:
            tree.heading(c, text=c.upper())
        tree.place(relx=0.02, rely=0.08, relwidth=0.96, relheight=0.78)

        def refresh():
            for i in tree.get_children():
                tree.delete(i)
            for r in listar_movs(order_desc=True):
                tree.insert("", "end", values=(r[0], datetime.fromisoformat(r[1]).strftime("%d/%m/%Y %H:%M:%S"), r[2], currency_br_real(r[3]), r[4]))
        refresh()

        btns = tk.Frame(frame, bg=PALETTE["panel"])
        btns.place(relx=0.02, rely=0.88, relwidth=0.96, height=48)
        btn_del = tk.Button(btns, text="Excluir Selecionado", bg=PALETTE["danger"], fg=PALETTE["white"], relief="flat", command=lambda: self._del_selected(tree))
        btn_del.pack(side="left", padx=6, pady=6)
        btn_back = tk.Button(btns, text="Voltar", bg=PALETTE["panel"], fg=PALETTE["muted"], relief="flat", command=self.show_dashboard)
        btn_back.pack(side="right", padx=6, pady=6)
        self.make_hover(btn_del, PALETTE["danger"], "#d34a45")
        self.make_hover(btn_back, PALETTE["panel"], "#071226")

        self.container.slide_to(frame, direction="left")

    def _del_selected(self, tree):
        sel = tree.selection()
        if not sel:
            messagebox.showinfo("Excluir", "Selecione uma movimentação.")
            return
        item = tree.item(sel[0])
        mov_id = item["values"][0]
        if messagebox.askyesno("Confirmar", "Deseja excluir a movimentação selecionada?"):
            excluir_mov(mov_id)
            self.show_movs()

    # ---------------------------
    # Graph carousel (tabs with slide animation)
    # ---------------------------
    def show_graph_carousel(self, start=0):
        frame = tk.Frame(self.container, bg=PALETTE["panel"])

        header = tk.Frame(frame, bg=PALETTE["panel"])
        header.place(relx=0.02, rely=0.02, relwidth=0.96, height=36)
        tk.Label(header, text="Gráficos Detalhados (carrossel)", bg=PALETTE["panel"], fg=PALETTE["white"], font=("Segoe UI", 12, "bold")).pack(side="left", padx=6)
        btn_back = tk.Button(header, text="⬅ Voltar Dashboard", bg=PALETTE["panel"], fg=PALETTE["muted"], relief="flat", command=self.show_dashboard)
        btn_back.pack(side="right", padx=6)
        self.make_hover(btn_back, PALETTE["panel"], "#071226")

        # container where each graph frame will be placed side-by-side (we will animate)
        carousel = tk.Frame(frame, bg=PALETTE["panel"])
        carousel.place(relx=0.02, rely=0.06, relwidth=0.96, relheight=0.88)

        # prepare graph frames
        graph_frames = []
        figs = self._create_all_figures()

        for idx, fig in enumerate(figs):
            gf = tk.Frame(carousel, bg=PALETTE["panel"])
            gf.place(relx=1.0, rely=0, relwidth=1, relheight=1)  # start off-screen
            # embed fig
            canvas = FigureCanvasTkAgg(fig, master=gf)
            canvas.draw()
            canvas.get_tk_widget().pack(fill="both", expand=True)
            graph_frames.append(gf)

        # show starting frame
        current_index = start
        if graph_frames:
            graph_frames[current_index].place(relx=0, rely=0, relwidth=1, relheight=1)

        # nav controls
        ctrl = tk.Frame(frame, bg=PALETTE["panel"])
        ctrl.place(relx=0.02, rely=0.96-0.02, relwidth=0.96, height=36, anchor="sw")
        lbl_idx = tk.Label(ctrl, text=f"{current_index+1} / {len(graph_frames)}", bg=PALETTE["panel"], fg=PALETTE["muted"], font=("Segoe UI", 10))
        lbl_idx.pack(side="left", padx=8)

        def go_to(new_index, direction):
            nonlocal current_index
            if new_index < 0 or new_index >= len(graph_frames) or new_index == current_index or self.container.animating:
                return
            old = graph_frames[current_index]
            new = graph_frames[new_index]
            # place new at right or left based on direction
            if direction == "next":
                new.place(relx=1, rely=0, relwidth=1, relheight=1)
                step = 0.04
                def anim(pos_new=1.0):
                    pos_new -= step
                    pos_old = pos_new - 1.0
                    old.place(relx=pos_old, rely=0, relwidth=1, relheight=1)
                    new.place(relx=pos_new, rely=0, relwidth=1, relheight=1)
                    if pos_new <= 0:
                        new.place(relx=0, rely=0, relwidth=1, relheight=1)
                        old.place_forget()
                        return
                    carousel.after(10, anim, pos_new)
                anim()
            else:
                # prev: new comes from left
                new.place(relx=-1, rely=0, relwidth=1, relheight=1)
                step = 0.04
                def anim(pos_new=-1.0):
                    pos_new += step
                    pos_old = pos_new + 1.0
                    old.place(relx=pos_old, rely=0, relwidth=1, relheight=1)
                    new.place(relx=pos_new, rely=0, relwidth=1, relheight=1)
                    if pos_new >= 0:
                        new.place(relx=0, rely=0, relwidth=1, relheight=1)
                        old.place_forget()
                        return
                    carousel.after(10, anim, pos_new)
                anim()
            current_index = new_index
            lbl_idx.config(text=f"{current_index+1} / {len(graph_frames)}")

        btn_prev = tk.Button(ctrl, text="◀ Anterior", bg=PALETTE["panel"], fg=PALETTE["white"], relief="flat", command=lambda: go_to(current_index-1, "prev"))
        btn_prev.pack(side="right", padx=6)
        btn_next = tk.Button(ctrl, text="Próximo ▶", bg=PALETTE["panel"], fg=PALETTE["white"], relief="flat", command=lambda: go_to(current_index+1, "next"))
        btn_next.pack(side="right", padx=6)
        self.make_hover(btn_prev, PALETTE["panel"], "#071226")
        self.make_hover(btn_next, PALETTE["panel"], "#071226")

        # keyboard navigation
        def on_key(e):
            if e.keysym in ("Right", "Down"):
                go_to(current_index+1, "next")
            elif e.keysym in ("Left", "Up"):
                go_to(current_index-1, "prev")
            elif e.keysym == "Escape":
                self.show_dashboard()
        frame.bind_all("<Key>", on_key)

        self.container.slide_to(frame, direction="left")

    def _create_all_figures(self):
        # returns list of matplotlib.Figure objects (Bar, Line, Pie, Area)
        entradas, saidas = resumo_totais()
        movimentos = listar_movs(order_desc=False)

        # prepare time series for line/area
        dates = []
        saldo_series = []
        cumulative = 0
        for _id, data, desc, valor, tipo in movimentos:
            dt = datetime.fromisoformat(data)
            if tipo == "entrada":
                cumulative += valor
            else:
                cumulative -= valor
            dates.append(dt)
            saldo_series.append(cumulative)

        figs = []

        # 1) BAR Entradas vs Saídas (big, clear)
        fig1 = plt.Figure(figsize=(8.5,5), dpi=110)
        ax1 = fig1.add_subplot(111)
        bars = ax1.bar(["Entradas", "Saídas"], [entradas, saidas], color=[PALETTE["success"], PALETTE["danger"]], alpha=0.9)
        ax1.set_title("Entradas vs Saídas", fontsize=12, pad=10)
        ax1.set_ylabel("Valor (R$)")
        ax1.set_xticks([0,1])
        ax1.grid(axis="y", alpha=0.15)
        # label values above bars
        for b in bars:
            h = b.get_height()
            ax1.text(b.get_x() + b.get_width()/2, h + max(1.0, h*0.02), currency_br_real(h), ha='center', va='bottom', fontsize=9)
        ax1.legend(["Entradas", "Saídas"])
        figs.append(fig1)

        # 2) LINE: evolução do saldo
        fig2 = plt.Figure(figsize=(8.5,5), dpi=110)
        ax2 = fig2.add_subplot(111)
        if dates:
            ax2.plot(dates, saldo_series, marker="o", color=PALETTE["accent"], linewidth=2)
            ax2.set_title("Evolução do Saldo ao Longo do Tempo", fontsize=12, pad=10)
            ax2.set_ylabel("Saldo (R$)")
            ax2.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m/%Y"))
            ax2.tick_params(axis='x', rotation=35)
            ax2.grid(alpha=0.12)
            # annotate last point
            ax2.annotate(currency_br_real(saldo_series[-1]), (dates[-1], saldo_series[-1]),
                         textcoords="offset points", xytext=(0,10), ha='center', fontsize=9, color=PALETTE["white"],
                         bbox=dict(boxstyle="round,pad=0.3", fc=PALETTE["panel"], ec=PALETTE["muted"]))
        else:
            ax2.text(0.5, 0.5, "Sem movimentações", horizontalalignment='center', verticalalignment='center', transform=ax2.transAxes, color=PALETTE["muted"])
            ax2.set_title("Evolução do Saldo ao Longo do Tempo", fontsize=12, pad=10)
        figs.append(fig2)

        # 3) PIE: proporção Entradas x Saídas
        fig3 = plt.Figure(figsize=(8.5,5), dpi=110)
        ax3 = fig3.add_subplot(111)
        values = [entradas if entradas>0 else 0.0001, saidas if saidas>0 else 0.0001]
        patches, texts, autotexts = ax3.pie(values, labels=["Entradas", "Saídas"], autopct=lambda p: f"{p:.1f}%", colors=[PALETTE["success"], PALETTE["danger"]], startangle=90)
        ax3.set_title("Proporção Entradas vs Saídas", fontsize=12, pad=10)
        # legend and nicer text
        ax3.legend(patches, [f"{currency_br_real(entradas)}", f"{currency_br_real(saidas)}"], title="Valores", loc="upper right")
        figs.append(fig3)

        # 4) AREA: Volume acumulado
        fig4 = plt.Figure(figsize=(8.5,5), dpi=110)
        ax4 = fig4.add_subplot(111)
        if dates:
            ax4.fill_between(dates, saldo_series, color=PALETTE["accent"], alpha=0.35)
            ax4.plot(dates, saldo_series, color=PALETTE["accent"], linewidth=1.6)
            ax4.set_title("Saldo Acumulado (Área)", fontsize=12, pad=10)
            ax4.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
            ax4.tick_params(axis='x', rotation=30)
            ax4.grid(alpha=0.1)
        else:
            ax4.text(0.5, 0.5, "Sem movimentações", horizontalalignment='center', verticalalignment='center', transform=ax4.transAxes, color=PALETTE["muted"])
            ax4.set_title("Saldo Acumulado (Área)", fontsize=12, pad=10)
        figs.append(fig4)

        return figs

# ---------------------------
# Start app
# ---------------------------
if __name__ == "__main__":
    criar_banco()
    app = CanesApp()
    app.mainloop()

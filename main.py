import sys, os, sqlite3, shutil, tempfile, subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QDateEdit, QListWidget, QListWidgetItem, QLineEdit, QTextEdit,
    QTabWidget, QMessageBox, QGroupBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QInputDialog, QFileDialog, QProgressDialog)
from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.worksheet.pagebreak import Break
from openpyxl.utils import get_column_letter

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DB_PATH = APP_DIR / "oblozenie.db"
TEMPLATE_PATH = RESOURCE_DIR / "template" / "Obłożenie_TAR_2026.12.04-06.xlsx"

def db():
    con=sqlite3.connect(DB_PATH)
    con.execute("CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY, first TEXT NOT NULL, last TEXT NOT NULL, active INTEGER DEFAULT 1)")
    con.execute("CREATE TABLE IF NOT EXISTS saved_sets(name TEXT PRIMARY KEY, employee_ids TEXT)")
    con.commit()
    return con

def employees():
    with db() as c:
        return c.execute("SELECT id,first,last FROM employees WHERE active=1 ORDER BY last,first").fetchall()

def full_name(row): return f"{row[1]} {row[2]}"

class EmployeeManager(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent); self.setWindowTitle("Baza pracowników"); self.resize(520,480)
        lay=QVBoxLayout(self); self.list=QListWidget(); lay.addWidget(self.list)
        row=QHBoxLayout()
        self.first=QLineEdit(); self.first.setPlaceholderText("Imię")
        self.last=QLineEdit(); self.last.setPlaceholderText("Nazwisko")
        row.addWidget(self.first); row.addWidget(self.last)
        add=QPushButton("Dodaj"); add.clicked.connect(self.add); row.addWidget(add); lay.addLayout(row)
        remove=QPushButton("Usuń zaznaczone"); remove.clicked.connect(self.remove); lay.addWidget(remove)
        close=QPushButton("Zamknij"); close.clicked.connect(self.accept); lay.addWidget(close); self.refresh()
    def refresh(self):
        self.list.clear()
        for e in employees():
            item=QListWidgetItem(full_name(e)); item.setData(Qt.UserRole,e[0]); self.list.addItem(item)
    def add(self):
        a,b=self.first.text().strip(),self.last.text().strip()
        if not a or not b: QMessageBox.warning(self,"Dane","Wpisz imię i nazwisko."); return
        with db() as c: c.execute("INSERT INTO employees(first,last) VALUES(?,?)",(a,b))
        self.first.clear(); self.last.clear(); self.refresh()
    def remove(self):
        ids=[i.data(Qt.UserRole) for i in self.list.selectedItems()]
        if ids:
            with db() as c: c.executemany("UPDATE employees SET active=0 WHERE id=?",[(x,) for x in ids])
            self.refresh()

class DayEditor(QDialog):
    """Przypisywanie grup pracowników do zadań w trzech zmianach."""
    def __init__(self, day, all_employees, previous=None, parent=None):
        super().__init__(parent); self.day=day; self.people=all_employees
        self.assignments=previous or [[],[],[]]
        self.setWindowTitle(f"Obłożenie dnia {day.strftime('%d.%m.%Y')}"); self.resize(1000,700)
        root=QVBoxLayout(self)
        root.addWidget(QLabel(f"<h2>Obłożenie dnia: {day.strftime('%d.%m.%Y')}</h2>"))
        self.tabs=QTabWidget(); root.addWidget(self.tabs)
        self.available=[]; self.task_edits=[]
        for shift in range(3):
            page=QWidget(); l=QHBoxLayout(page)
            left=QVBoxLayout(); left.addWidget(QLabel("Pracownicy dostępni na ten dzień (zaznacz wiele osób):"))
            chooser=QListWidget(); chooser.setSelectionMode(QListWidget.MultiSelection)
            for e in all_employees:
                it=QListWidgetItem(full_name(e)); it.setData(Qt.UserRole,e[0]); chooser.addItem(it)
            left.addWidget(chooser)
            hint=QLabel("Zaznacz pracowników, a następnie dodaj ich do zadania. Możesz przypisywać kolejne grupy.")
            hint.setWordWrap(True); left.addWidget(hint); l.addLayout(left,1)
            right=QVBoxLayout(); right.addWidget(QLabel("Przypisanie zadania"))
            task=QTextEdit(); task.setPlaceholderText("Wpisz opis pracy dla zaznaczonych pracowników…"); task.setMaximumHeight(150)
            right.addWidget(task)
            add=QPushButton("Przypisz zaznaczonych do zadania"); right.addWidget(add)
            groups=QListWidget(); right.addWidget(QLabel("Zadania i przypisani pracownicy:")); right.addWidget(groups,1)
            remove=QPushButton("Usuń zaznaczone przypisanie"); right.addWidget(remove)
            state={"chooser":chooser,"task":task,"groups":groups,"assigned":[]}
            def add_group(st=state):
                selected=st["chooser"].selectedItems(); txt=st["task"].toPlainText().strip()
                if not selected or not txt:
                    QMessageBox.information(self,"Brak danych","Zaznacz co najmniej jednego pracownika i wpisz zadanie."); return
                ids=[x.data(Qt.UserRole) for x in selected]
                if any(x in st["assigned"] for x in ids):
                    QMessageBox.warning(self,"Pracownik już przypisany","Osoba została już przypisana do zadania na tej zmianie."); return
                names=[full_name(next(e for e in self.people if e[0]==x)) for x in ids]
                st["groups"].addItem(" / ".join(names)+"  —  "+txt)
                st["assigned"].extend(ids)
                st["task"].clear()
                for x in selected: x.setSelected(False)
                self.assignments[shift].append({"employee_ids":ids,"names":names,"task":txt})
            def remove_group(st=state,sh=shift):
                ix=st["groups"].currentRow()
                if ix<0:return
                group=self.assignments[sh].pop(ix)
                for x in group["employee_ids"]:
                    if x in st["assigned"]: st["assigned"].remove(x)
                st["groups"].takeItem(ix)
            add.clicked.connect(add_group); remove.clicked.connect(remove_group)
            for g in self.assignments[shift]:
                st_ids=g["employee_ids"]; st["assigned"].extend(st_ids)
                st["groups"].addItem(" / ".join(g["names"])+" — "+g["task"])
            self.available.append(state); self.tabs.addTab(page,f"Zmiana {['I','II','III'][shift]}")
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Zatwierdź dzień")
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); root.addWidget(buttons)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("Generator Obłożenia TAR"); self.resize(760,560)
        self.days=[]; self.current=0; self.data={}
        w=QWidget(); self.setCentralWidget(w); root=QVBoxLayout(w)
        title=QLabel("<h1>GENERATOR OBŁOŻENIA TAR</h1><p>Wybierz okres, wypełnij kolejne dni i wygeneruj dokument.</p>")
        root.addWidget(title)
        form=QGroupBox("Stwórz obłożenie"); f=QFormLayout(form)
        self.start=QDateEdit(); self.start.setCalendarPopup(True); self.start.setDate(date.today())
        self.end=QDateEdit(); self.end.setCalendarPopup(True); self.end.setDate(date.today()+timedelta(days=2))
        f.addRow("Data od:",self.start); f.addRow("Data do:",self.end); root.addWidget(form)
        self.plan=QTextEdit(); self.plan.setPlaceholderText("Plany produkcyjne / postoje / uruchomienia…"); self.plan.setMaximumHeight(100)
        root.addWidget(QLabel("Plany produkcyjne (nagłówek):")); root.addWidget(self.plan)
        buttons=QHBoxLayout()
        create=QPushButton("Utwórz obłożenie"); create.clicked.connect(self.create); buttons.addWidget(create)
        people=QPushButton("Baza pracowników"); people.clicked.connect(lambda: EmployeeManager(self).exec()); buttons.addWidget(people)
        root.addLayout(buttons)
        self.status=QLabel("Gotowy. Najpierw dodaj pracowników do bazy."); root.addWidget(self.status)
        self.edit=QPushButton("Otwórz / edytuj bieżący dzień"); self.edit.clicked.connect(self.edit_day); self.edit.setEnabled(False); root.addWidget(self.edit)
        self.next=QPushButton("Zapisz dzień i przejdź dalej"); self.next.clicked.connect(self.next_day); self.next.setEnabled(False); root.addWidget(self.next)
        self.export=QPushButton("Generuj Excel i PDF"); self.export.clicked.connect(self.export_files); self.export.setEnabled(False); root.addWidget(self.export)
    def create(self):
        start=self.start.date().toPython(); end=self.end.date().toPython()
        if end<start: QMessageBox.warning(self,"Okres","Data końcowa nie może być wcześniejsza."); return
        if not employees(): QMessageBox.warning(self,"Baza pracowników","Najpierw dodaj pracowników w bazie."); return
        self.days=[]; d=start
        while d<=end: self.days.append(d); d+=timedelta(days=1)
        self.data={d:[[],[],[]] for d in self.days}; self.current=0; self.plan_text=self.plan.toPlainText()
        self.edit.setEnabled(True); self.next.setEnabled(True); self.export.setEnabled(True)
        self.status.setText(f"Utworzono okres {start:%d.%m.%Y} – {end:%d.%m.%Y} ({len(self.days)} dni).")
        self.edit_day()
    def edit_day(self):
        if not self.days:return
        d=self.days[self.current]
        dlg=DayEditor(d,employees(),self.data[d],self)
        if dlg.exec(): self.data[d]=dlg.assignments; self.status.setText(f"Zapisano {d:%d.%m.%Y}. Dzień {self.current+1}/{len(self.days)}.")
    def next_day(self):
        if not self.days:return
        if self.current<len(self.days)-1: self.current+=1; self.edit_day()
        else: QMessageBox.information(self,"Gotowe","Wprowadzono ostatni dzień. Możesz wygenerować dokument.")
    def export_files(self):
        if not TEMPLATE_PATH.exists():
            QMessageBox.critical(self,"Brak wzoru",f"Nie znaleziono szablonu:\n{TEMPLATE_PATH}"); return
        xlsx,_=QFileDialog.getSaveFileName(self,"Zapisz obłożenie Excel",f"Obłożenie_TAR_{self.days[0]:%Y.%m.%d}-{self.days[-1]:%Y.%m.%d}.xlsx","Excel (*.xlsx)")
        if not xlsx:return
        try:
            build_excel(TEMPLATE_PATH,Path(xlsx),self.days,self.data,self.plan_text)
            pdf=str(Path(xlsx).with_suffix(".pdf"))
            success=convert_pdf(Path(xlsx),Path(pdf))
            if success: QMessageBox.information(self,"Gotowe",f"Utworzono:\n{xlsx}\n{pdf}")
            else: QMessageBox.information(self,"Excel gotowy",f"Utworzono Excel:\n{xlsx}\n\nPDF nie został automatycznie utworzony. Otwórz plik w Excelu lub LibreOffice i wybierz Eksportuj do PDF.")
        except Exception as e: QMessageBox.critical(self,"Błąd generowania",str(e))
    def closeEvent(self,event):
        event.accept()

def copy_row(ws, source, target):
    ws.row_dimensions[target].height=ws.row_dimensions[source].height
    ws.row_dimensions[target].hidden=ws.row_dimensions[source].hidden
    for col in range(1,10):
        a=ws.cell(source,col); b=ws.cell(target,col)
        if isinstance(b,MergedCell): continue
        b._style=a._style; b.number_format=a.number_format
        b.alignment=a.alignment; b.protection=a.protection
        b.value=a.value
    for rng in list(ws.merged_cells.ranges):
        if rng.min_row==source and rng.max_row==source:
            ws.merge_cells(start_row=target,start_column=rng.min_col,end_row=target,end_column=rng.max_col)

def build_excel(template,out,days,data,plan_text):
    wb=load_workbook(template); ws=wb[wb.sheetnames[0]]
    # Header period and plans, preserving all template styles.
    ws["C2"]=f"OBŁOŻENIE PRACOWNIKÓW TAR W DNIU {days[0]:%d-%m.%Y}"+(f" – {days[-1]:%d.%m.%Y}" if len(days)>1 else "")
    ws["B3"]="Plany produkcyjne:"
    # User's plan text can contain per-date lines; keep in merged template area.
    lines=plan_text.strip().splitlines() if plan_text.strip() else []
    ws["B4"]="\\n".join(lines[:1])
    ws["B5"]="\\n".join(lines[1:])
    # Header place/date: retain date style
    ws["H1"]=f"Polkowice {date.today():%d.%m.%Y}"
    page_count=(len(days)+2)//3
    # create additional pages by copying rows 1:57 to vertical page sections
    base_max=57
    for pg in range(1,page_count):
        offset=pg*base_max
        # Copy values/styles and row heights, then restore merges for translated ranges
        original_merges=list(ws.merged_cells.ranges)
        for r in range(1,base_max+1):
            copy_row(ws,r,r+offset)
        for rng in original_merges:
            ws.merge_cells(start_row=rng.min_row+offset,start_column=rng.min_col,end_row=rng.max_row+offset,end_column=rng.max_col)
        # page-level static header/footer are copied; page-specific header gets updated below
        ws[f"C{2+offset}"]=f"OBŁOŻENIE PRACOWNIKÓW TAR W DNIU {days[min(pg*3,len(days)-1)]:%d-%m.%Y} – {days[min(pg*3+2,len(days)-1)]:%d-%m.%Y}"
        ws[f"H{1+offset}"]=f"Polkowice {date.today():%d.%m.%Y}"
    # Map each day to 16-row block at row 7,23,39 on each page
    for idx,d in enumerate(days):
        pg=idx//3; slot=idx%3; off=pg*base_max; start=7+slot*16+off
        ws.cell(start,1).value=d
        # cells for shift headers and employee lists
        shift_cols=[1,4,7]
        for sh,col in enumerate(shift_cols):
            # overwrite names in 5 positions, preserve number cells
            for pos in range(5):
                row=start+4+pos
                cell=ws.cell(row,col+1)
                if isinstance(cell,MergedCell): continue
                cell.value=None
            groups=data.get(d,[[],[],[]])[sh]
            all_ids=[]; tasks=[]
            for g in groups:
                all_ids.extend(g.get("names",[])); tasks.append(g.get("task",""))
            names=list(dict.fromkeys(all_ids))[:5]
            for pos in range(5):
                cell=ws.cell(start+4+pos,col+1)
                if not isinstance(cell,MergedCell): cell.value=names[pos] if pos<len(names) else None
            # Task text block, merge top-left cell (col)
            taskcell=ws.cell(start+9,col)
            if not isinstance(taskcell,MergedCell): taskcell.value="\\n".join(f"{n}. {t}" for n,t in enumerate(tasks,1))
    # print setup and per-3-day page breaks
    ws.print_area=f"A1:I{page_count*base_max}"
    ws.page_setup.orientation="portrait"; ws.page_setup.paperSize=ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth=1; ws.page_setup.fitToHeight=0
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.row_breaks.brk=[]
    for pg in range(1,page_count):
        ws.row_breaks.append(Break(id=pg*base_max))
    wb.save(out)

def convert_pdf(xlsx,pdf):
    # LibreOffice headless if available. Can also work with installed Excel via manual export.
    for cmd in ("libreoffice","soffice"):
        path=shutil.which(cmd)
        if path:
            try:
                subprocess.run([path,"--headless","--convert-to","pdf","--outdir",str(pdf.parent),str(xlsx)],check=True,timeout=90,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                generated=pdf.parent/(xlsx.stem+".pdf")
                return generated.exists()
            except Exception: pass
    return False

if __name__=="__main__":
    app=QApplication(sys.argv); app.setStyle("Fusion")
    win=MainWindow(); win.show(); sys.exit(app.exec())

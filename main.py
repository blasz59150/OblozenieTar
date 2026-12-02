import sys, os, sqlite3
from pathlib import Path
from datetime import date, datetime, timedelta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QDateEdit, QListWidget, QListWidgetItem, QLineEdit,
    QTextEdit, QTabWidget, QMessageBox, QGroupBox, QDialog, QDialogButtonBox,
    QFormLayout, QFileDialog, QComboBox
)
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor, white, black
from reportlab.pdfbase.pdfmetrics import stringWidth

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DB_PATH = APP_DIR / "oblozenie.db"
SHIFTS = ("Zmiana I", "Zmiana II", "Zmiana III")
MAX_PEOPLE = 5

def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY, first TEXT NOT NULL, last TEXT NOT NULL, active INTEGER DEFAULT 1)")
    con.commit()
    return con

def get_employees():
    with db() as c:
        return c.execute("SELECT id,first,last FROM employees WHERE active=1 ORDER BY last,first").fetchall()

def name_of(row):
    return f"{row[1]} {row[2]}"

class EmployeeManager(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Baza pracowników")
        self.resize(520, 460)
        layout=QVBoxLayout(self)
        self.list=QListWidget(); layout.addWidget(self.list)
        row=QHBoxLayout()
        self.first=QLineEdit(); self.first.setPlaceholderText("Imię")
        self.last=QLineEdit(); self.last.setPlaceholderText("Nazwisko")
        row.addWidget(self.first); row.addWidget(self.last)
        add=QPushButton("Dodaj pracownika"); add.clicked.connect(self.add); row.addWidget(add)
        layout.addLayout(row)
        remove=QPushButton("Usuń zaznaczonych"); remove.clicked.connect(self.remove); layout.addWidget(remove)
        close=QPushButton("Zamknij"); close.clicked.connect(self.accept); layout.addWidget(close)
        self.refresh()
    def refresh(self):
        self.list.clear()
        for e in get_employees():
            item=QListWidgetItem(name_of(e)); item.setData(Qt.UserRole,e[0]); self.list.addItem(item)
    def add(self):
        first,last=self.first.text().strip(),self.last.text().strip()
        if not first or not last:
            QMessageBox.warning(self,"Dane","Wpisz imię i nazwisko."); return
        with db() as c: c.execute("INSERT INTO employees(first,last) VALUES(?,?)",(first,last))
        self.first.clear(); self.last.clear(); self.refresh()
    def remove(self):
        ids=[i.data(Qt.UserRole) for i in self.list.selectedItems()]
        if ids:
            with db() as c: c.executemany("UPDATE employees SET active=0 WHERE id=?",[(x,) for x in ids])
            self.refresh()

class ShiftEditor(QWidget):
    def __init__(self, shift_index, people, saved, parent_dialog):
        super().__init__()
        self.shift_index=shift_index
        self.people=people
        self.parent_dialog=parent_dialog
        self.groups=[dict(g) for g in saved]
        root=QHBoxLayout(self)
        left=QVBoxLayout()
        left.addWidget(QLabel("Pracownicy na tej zmianie (zaznacz grupę):"))
        self.chooser=QListWidget(); self.chooser.setSelectionMode(QListWidget.MultiSelection)
        for e in people:
            item=QListWidgetItem(name_of(e)); item.setData(Qt.UserRole,e[0]); self.chooser.addItem(item)
        left.addWidget(self.chooser,1)
        left.addWidget(QLabel("Zadanie dla zaznaczonych osób:"))
        self.task=QTextEdit(); self.task.setPlaceholderText("Opis zadania / zakres prac"); self.task.setMaximumHeight(120)
        left.addWidget(self.task)
        add=QPushButton("Przypisz grupę do zadania"); add.clicked.connect(self.add_group); left.addWidget(add)
        root.addLayout(left,1)
        right=QVBoxLayout()
        right.addWidget(QLabel("Grupy zadań — kliknij grupę, aby ją usunąć:"))
        self.group_list=QListWidget(); right.addWidget(self.group_list,1)
        remove=QPushButton("Usuń wybraną grupę"); remove.clicked.connect(self.remove_group); right.addWidget(remove)
        self.summary=QLabel(); self.summary.setWordWrap(True); right.addWidget(self.summary)
        root.addLayout(right,1)
        self.refresh_groups()
    def assigned_ids(self):
        return {eid for group in self.groups for eid in group["employee_ids"]}
    def add_group(self):
        selected=self.chooser.selectedItems()
        task=self.task.toPlainText().strip()
        if not selected or not task:
            QMessageBox.warning(self,"Niekompletne przypisanie","Zaznacz pracowników i wpisz zadanie."); return
        ids=[x.data(Qt.UserRole) for x in selected]
        assigned=self.assigned_ids()
        if any(x in assigned for x in ids):
            QMessageBox.warning(self,"Powtórne przypisanie","Pracownik jest już przypisany do zadania na tej zmianie."); return
        if len(assigned)+len(ids)>MAX_PEOPLE:
            QMessageBox.warning(self,"Limit arkusza",f"Wzór przewiduje maksymalnie {MAX_PEOPLE} pracowników na zmianę."); return
        names=[name_of(next(e for e in self.people if e[0]==eid)) for eid in ids]
        self.groups.append({"employee_ids":ids,"names":names,"task":task})
        self.task.clear()
        for item in selected: item.setSelected(False)
        self.refresh_groups()
    def remove_group(self):
        index=self.group_list.currentRow()
        if index>=0:
            self.groups.pop(index); self.refresh_groups()
    def refresh_groups(self):
        self.group_list.clear()
        assigned=self.assigned_ids()
        index_by_id={}
        for idx,g in enumerate(self.groups,1):
            nums=[]
            for eid in g["employee_ids"]:
                if eid not in index_by_id: index_by_id[eid]=len(index_by_id)+1
                nums.append(str(index_by_id[eid]))
            self.group_list.addItem(f"Prac. {', '.join(nums)}: {' / '.join(g['names'])} — {g['task']}")
        unassigned=[name_of(e) for e in self.people if e[0] not in assigned]
        self.summary.setText("Przypisani: %d/%d\nBez zadania: %s"%(len(assigned),MAX_PEOPLE,", ".join(unassigned) if unassigned else "brak"))
    def get_groups(self):
        return self.groups

class DayEditor(QDialog):
    def __init__(self, day, people, saved, parent=None):
        super().__init__(parent)
        self.day=day; self.people=people
        self.setWindowTitle(f"Obłożenie — {day:%d.%m.%Y}")
        self.resize(1100,720)
        root=QVBoxLayout(self)
        root.addWidget(QLabel(f"<h2>Obłożenie dnia {day:%d.%m.%Y}</h2>"))
        self.tabs=QTabWidget(); root.addWidget(self.tabs,1)
        self.shift_widgets=[]
        for i,label in enumerate(SHIFTS):
            widget=ShiftEditor(i,people,saved[i],self)
            self.shift_widgets.append(widget); self.tabs.addTab(widget,label)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Zapisz dzień")
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
    def get_data(self):
        return [w.get_groups() for w in self.shift_widgets]

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OblozenieTar — generator PDF")
        self.resize(800,610)
        self.days=[]; self.data={}; self.current=0; self.plan_text=""
        root=QWidget(); self.setCentralWidget(root); layout=QVBoxLayout(root)
        layout.addWidget(QLabel("<h1>OBŁOŻENIE TAR</h1><p>Przypisz pracowników do grup zadań i wygeneruj gotowy PDF.</p>"))
        group=QGroupBox("Zakres raportu"); form=QFormLayout(group)
        self.start=QDateEdit(); self.start.setCalendarPopup(True); self.start.setDate(date.today())
        self.end=QDateEdit(); self.end.setCalendarPopup(True); self.end.setDate(date.today())
        form.addRow("Data od:",self.start); form.addRow("Data do:",self.end); layout.addWidget(group)
        layout.addWidget(QLabel("Plany produkcyjne / informacje do nagłówka:"))
        self.plan=QTextEdit(); self.plan.setPlaceholderText("Wpisz plan lub informacje, które mają pojawić się w nagłówku PDF…"); self.plan.setMaximumHeight(100); layout.addWidget(self.plan)
        row=QHBoxLayout()
        employees=QPushButton("Baza pracowników"); employees.clicked.connect(self.manage_employees); row.addWidget(employees)
        create=QPushButton("Utwórz okres i edytuj dzień"); create.clicked.connect(self.create_period); row.addWidget(create)
        layout.addLayout(row)
        nav=QHBoxLayout()
        nav.addWidget(QLabel("Dzień do edycji:"))
        self.day_select=QComboBox(); self.day_select.currentIndexChanged.connect(self.select_day); nav.addWidget(self.day_select,1)
        edit=QPushButton("Edytuj dzień"); edit.clicked.connect(self.edit_day); nav.addWidget(edit)
        layout.addLayout(nav)
        self.status=QLabel("Dodaj pracowników, utwórz okres, a następnie przypisuj grupy zadań."); self.status.setWordWrap(True); layout.addWidget(self.status)
        export=QPushButton("GENERUJ GOTOWY PDF"); export.setMinimumHeight(48); export.clicked.connect(self.export_pdf); layout.addWidget(export)
    def manage_employees(self):
        EmployeeManager(self).exec()
    def create_period(self):
        first=self.start.date().toPython(); last=self.end.date().toPython()
        if last<first:
            QMessageBox.warning(self,"Zakres dat","Data końcowa nie może być wcześniejsza."); return
        if not get_employees():
            QMessageBox.warning(self,"Baza pracowników","Najpierw dodaj pracowników."); return
        self.days=[]; d=first
        while d<=last:
            self.days.append(d); d+=timedelta(days=1)
        self.data={d:[[],[],[]] for d in self.days}
        self.current=0; self.plan_text=self.plan.toPlainText()
        self.day_select.blockSignals(True); self.day_select.clear()
        for d in self.days: self.day_select.addItem(d.strftime("%d.%m.%Y"))
        self.day_select.setCurrentIndex(0); self.day_select.blockSignals(False)
        self.status.setText(f"Utworzono {len(self.days)} dni. Każdy dzień zaczyna się pusty — bez danych ze wzoru.")
        self.edit_day()
    def select_day(self,index):
        if 0<=index<len(self.days): self.current=index
    def edit_day(self):
        if not self.days: return
        self.current=self.day_select.currentIndex()
        day=self.days[self.current]
        dlg=DayEditor(day,get_employees(),self.data[day],self)
        if dlg.exec():
            self.data[day]=dlg.get_data()
            self.status.setText(f"Zapisano {day:%d.%m.%Y}. Przypisania zapisane w pamięci bieżącego raportu.")
    def export_pdf(self):
        if not self.days:
            QMessageBox.warning(self,"Brak okresu","Najpierw utwórz okres raportu."); return
        filename=f"Oblozenie_TAR_{self.days[0]:%Y%m%d}-{self.days[-1]:%Y%m%d}.pdf"
        path,_=QFileDialog.getSaveFileName(self,"Zapisz gotowy PDF",filename,"PDF (*.pdf)")
        if not path: return
        try:
            create_pdf(Path(path),self.days,self.data,self.plan_text)
            QMessageBox.information(self,"PDF gotowy",f"Raport zapisano:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self,"Błąd PDF",str(exc))

def register_polish_font():
    candidates=[
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/Arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    ]
    for p in candidates:
        if p.exists():
            try: pdfmetrics.registerFont(TTFont("Polish",str(p))); return "Polish"
            except Exception: pass
    return "Helvetica"

def draw_wrapped(c, text, x, y, width, font, size, leading, max_lines=None):
    text=(text or "").replace("\\r","")
    lines=[]
    for paragraph in text.split("\\n"):
        words=paragraph.split()
        if not words:
            lines.append(""); continue
        line=""
        for word in words:
            trial=(line+" "+word).strip()
            if stringWidth(trial,font,size)<=width or not line:
                line=trial
            else:
                lines.append(line); line=word
        if line: lines.append(line)
    if max_lines is not None and len(lines)>max_lines:
        lines=lines[:max_lines]
        if lines: lines[-1]=lines[-1].rstrip(" .")+"…"
    c.setFont(font,size)
    for line in lines:
        c.drawString(x,y,line); y-=leading
    return y

def create_pdf(path, days, data, plan_text):
    font=register_polish_font()
    page_w,page_h=A4
    c=canvas.Canvas(str(path),pagesize=A4)
    c.setTitle("Obłożenie pracowników TAR")
    margin=30
    page_days=3
    for page_start in range(0,len(days),page_days):
        subset=days[page_start:page_start+page_days]
        c.setFillColor(HexColor("#9D2634")); c.setFont(font,13)
        title=f"OBŁOŻENIE PRACOWNIKÓW TAR — {subset[0]:%d.%m.%Y}"
        if len(subset)>1: title+=f" – {subset[-1]:%d.%m.%Y}"
        c.drawCentredString(page_w/2,page_h-34,title)
        c.setFillColor(black); c.setFont(font,8)
        c.drawRightString(page_w-margin,page_h-49,f"Polkowice {date.today():%d.%m.%Y}")
        c.setFont(font,9); c.drawString(margin,page_h-52,"Plany produkcyjne:")
        draw_wrapped(c,plan_text,margin+88,page_h-52,page_w-2*margin-88,font,8,10,max_lines=3)
        top=page_h-82
        block_h=(top-42)/3
        for local_idx,day in enumerate(subset):
            y_top=top-local_idx*block_h
            y_bottom=y_top-block_h+3
            # day band
            c.setFillColor(HexColor("#E9DFC8")); c.setStrokeColor(HexColor("#555555"))
            c.rect(margin,y_top-18,page_w-2*margin,18,fill=1,stroke=1)
            c.setFillColor(black); c.setFont(font,10)
            c.drawCentredString(page_w/2,y_top-13,day.strftime("%d.%m.%Y"))
            col_w=(page_w-2*margin)/3
            for shift in range(3):
                x=margin+shift*col_w
                c.setFillColor(HexColor("#E9DFC8")); c.rect(x,y_top-36,col_w,18,fill=1,stroke=1)
                c.setFillColor(black); c.setFont(font,9); c.drawCentredString(x+col_w/2,y_top-31,SHIFTS[shift])
                c.setFont(font,8); c.drawCentredString(x+col_w/2,y_top-49,"Dozór: UR TER")
                c.drawCentredString(x+col_w/2,y_top-61,"Praca w systemie 4-bryg.")
                # employee list
                groups=data.get(day,[[],[],[]])[shift]
                employees_in_shift=[]
                task_lines=[]
                for group in groups:
                    for eid,nm in zip(group.get("employee_ids",[]),group.get("names",[])):
                        if nm not in [n for _,n in employees_in_shift]:
                            employees_in_shift.append((eid,nm))
                employees_in_shift=employees_in_shift[:MAX_PEOPLE]
                slot_by_id={}
                yy=y_top-77
                c.setFont(font,7.5)
                for slot in range(MAX_PEOPLE):
                    c.drawString(x+8,yy,f"{slot+1}.")
                    nm=employees_in_shift[slot][1] if slot<len(employees_in_shift) else ""
                    draw_wrapped(c,nm,x+24,yy,col_w-30,font,7.5,8,max_lines=1)
                    if slot<len(employees_in_shift): slot_by_id[employees_in_shift[slot][0]]=slot+1
                    yy-=10
                # task region, bounded to remaining block
                task_y=yy-2
                c.setStrokeColor(HexColor("#777777")); c.line(x,y_top-132,x+col_w,y_top-132)
                for group in groups:
                    nums=[str(slot_by_id[eid]) for eid in group.get("employee_ids",[]) if eid in slot_by_id]
                    if nums:
                        task_lines.append(f"{','.join(nums)}. {group.get('task','')}")
                draw_wrapped(c,"\\n".join(task_lines),x+6,task_y,col_w-12,font,7,8,max_lines=18)
                c.rect(x,y_bottom,col_w,y_top-36-y_bottom,fill=0,stroke=1)
            c.setStrokeColor(HexColor("#555555")); c.line(margin,y_bottom,page_w-margin,y_bottom)
        c.setFont(font,8); c.drawString(margin,24,"Sztygar TAR")
        c.drawRightString(page_w-margin,24,f"Strona {page_start//3+1}")
        c.showPage()
    c.save()

if __name__=="__main__":
    app=QApplication(sys.argv); app.setStyle("Fusion")
    MainWindow().show()
    sys.exit(app.exec())

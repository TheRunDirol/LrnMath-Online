import re

STYLE = """
* { font-family:'Inter','Segoe UI',sans-serif; color:#e5edf5; font-size:14px; }
QMainWindow,QDialog { background:#071019; }
QWidget { color:#e5edf5; }
QWidget#TopBar { background:#09131d; border-bottom:1px solid #1b2b39; }
QFrame#Sidebar { background:#09131d; border-right:1px solid #1b2b39; }
QFrame#AiPanel { background:#09131d; border-left:1px solid #1b2b39; }
QDialog#AiChat { background:transparent; }
QLabel#Brand { color:#f6f7fb; font-size:14px; font-weight:750; }
QLabel#BrandMark { color:#06151b; background:#00dce9; border-radius:7px; font-size:16px; font-weight:900; }
QLabel#Title { font-size:25px; font-weight:750; color:#f4f8fc; }
QLabel#Eyebrow { color:#02dce8; font-size:10px; font-weight:800; letter-spacing:1px; }
QLabel#Muted { color:#96a6b6; }
QLabel#Section { font-size:10px; color:#8294a5; font-weight:800; letter-spacing:1px; }
QPushButton { background:#10202c; border:1px solid #203543; border-radius:9px; padding:9px 13px; color:#e0e9f1; min-height:24px; icon-size:18px 18px; }
QPushButton:hover { background:#142b38; border-color:#087f8b; color:#f4ffff; }
QPushButton#Accent { background:#00d8e7; color:#06141a; font-weight:800; border:0; }
QPushButton#Accent:hover { background:#20edfa; }
QPushButton#Gradient { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #00d8e7,stop:1 #15b8c8); border:0; color:#07151b; font-weight:800; }
QPushButton#Ghost,QPushButton#TopIcon,QPushButton#TopAvatar { background:transparent; border:1px solid transparent; color:#9eb0bf; }
QPushButton#Ghost:hover,QPushButton#TopIcon:hover,QPushButton#TopAvatar:hover { background:#102430; border-color:#1c5660; color:#ffffff; }
QPushButton#QuickAction { background:#0a1d28; border:1px solid #075966; border-radius:17px; padding:6px 8px; font-size:11px; min-height:22px; }
QPushButton#AiRestore { background:#0b202b; border:1px solid #075966; border-radius:10px; padding:5px 8px; }
QPushButton#AiRestore:hover { background:#10313a; border-color:#00aeba; }
QPushButton#AiRestore:pressed { background:#07515a; }
QLabel#XpBadge { color:#f3c64f; font-weight:800; font-size:12px; background:#201d17; border:1px solid #4b3a1e; border-radius:14px; padding:6px 12px; }
QLineEdit#TopSearch { background:#071019; border:1px solid #243746; border-radius:18px; padding:8px 13px; }
QTreeWidget { background:transparent; border:0; outline:0; }
QTreeWidget::item { padding:6px 7px; border-radius:7px; min-height:25px; color:#a9bac8; }
QTreeWidget::item:hover { background:#102430; color:#e9f4fa; }
QTreeWidget::item:selected { background:#073c43; color:#00e5f1; }
QFrame#Card { background:#0d1924; border:1px solid #20303d; border-radius:14px; }
QFrame#Inset { background:#09131d; border:1px solid #20303d; border-radius:10px; }
QFrame#Hero { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #101e2a,stop:0.6 #102632,stop:1 #0a3039); border:1px solid #203642; border-radius:15px; }
QFrame#ChatAssistant { background:#101d28; border:1px solid #203543; border-radius:12px; }
QFrame#ChatUser { background:#06323b; border:1px solid #075966; border-radius:12px; }
QLabel#KpiValue { font-size:24px; font-weight:750; color:#f2f7fa; }
QLabel#KpiCaption { color:#8fa0af; font-size:10px; font-weight:700; letter-spacing:0.7px; }
QLabel#Cyan { color:#00dce9; }
QLineEdit,QTextEdit,QPlainTextEdit,QComboBox { background:#08131d; border:1px solid #243746; border-radius:9px; padding:9px; selection-background-color:#00a9b8; }
QTextEdit { line-height:1.5; }
QComboBox::drop-down { border:0; }
QTabWidget::pane { border:0; border-top:1px solid #20303d; top:0; }
QTabBar::tab { background:transparent; padding:11px 14px; margin-right:4px; color:#96a6b6; border:1px solid transparent; border-radius:9px; font-size:13px; font-weight:650; }
QTabBar::tab:hover { background:#0d1924; color:#e9edf5; }
QTabBar::tab:selected { background:#073a42; color:#00e0ee; border-color:#087887; }
QSplitter::handle { background:#142633; border-radius:3px; }
QSplitter::handle:horizontal { width:4px; margin:5px 0; }
QSplitter::handle:hover { background:#087e91; }
QToolButton { background:#08131d; border:1px solid #243746; border-radius:7px; padding:6px 9px; }
QToolButton:hover { border-color:#087e91; color:#00dce9; }
QProgressBar { background:#101c27; border:0; border-radius:4px; height:7px; color:#8798a7; text-align:center; }
QProgressBar::chunk { background:#00d8e7; border-radius:4px; }
QScrollArea,QScrollArea QWidget { border:0; background:transparent; }
QScrollBar:vertical { background:#09131d; width:8px; margin:2px; }
QScrollBar::handle:vertical { background:#314453; border-radius:4px; min-height:28px; }
QScrollBar::handle:vertical:hover { background:#0d93a4; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QListWidget { background:transparent; border:0; }
QListWidget::item { background:#0d1924; border:1px solid #20303d; border-radius:9px; padding:12px; margin:4px 0; }
QListWidget::item:selected { border-color:#0b8a98; background:#0c2931; }
QMessageBox { background:#09131d; }
QToolTip { background:#10202c; color:#e5edf5; border:1px solid #304758; border-radius:7px; padding:5px 8px; }
QMenu { background:#0d1924; color:#e5edf5; border:1px solid #253b4b; border-radius:9px; padding:5px; }
QMenu::item { padding:7px 22px; border-radius:5px; }
QMenu::item:selected { background:#123844; color:#eaffff; }
QPushButton { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #122534,stop:1 #0e1d2a); border-color:#263b4c; border-radius:10px; }
QPushButton:hover { background:#152c3b; border-color:#257c89; }
QPushButton:pressed { background:#0c2631; border-color:#13a9b6; }
QPushButton:focus { border-color:#218b98; }
QPushButton:disabled { background:#172735; border-color:#344b5a; color:#aabac8; }
QPushButton#Accent { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #28d1d6,stop:1 #13b8c5); color:#06151b; }
QPushButton#Accent:hover { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #54e2e4,stop:1 #23c8d1); border-color:transparent; }
QPushButton#Accent:pressed { background:#0fa8b6; color:#f2ffff; }
QPushButton#Accent:disabled { background:#24454b; border:1px solid #38656a; color:#b9d4d6; }
QPushButton#Gradient { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #28d1d6,stop:1 #13b8c5); }
QLineEdit,QTextEdit,QPlainTextEdit,QComboBox { background:#091622; border-color:#263b4c; border-radius:10px; }
QLineEdit:hover,QTextEdit:hover,QPlainTextEdit:hover,QComboBox:hover { border-color:#34586b; }
QLineEdit:focus,QTextEdit:focus,QPlainTextEdit:focus,QComboBox:focus { border-color:#1aabb8; background:#0b1925; }
QComboBox QAbstractItemView { background:#0d1924; color:#e5edf5; selection-background-color:#12434d; border:1px solid #304758; outline:0; }
QTabBar::tab { border-radius:10px; }
QTabBar::tab:selected { background:#103943; color:#72edf0; border-color:#167c88; }
QTabBar::tab:!selected:hover { background:#102430; border-color:#1c3a48; }
QRadioButton,QCheckBox { spacing:10px; padding:9px 11px; background:#0b1824; border:1px solid #203747; border-radius:9px; }
QRadioButton:hover,QCheckBox:hover { background:#102533; border-color:#276474; }
QRadioButton:checked,QCheckBox:checked { background:#0e3440; border-color:#168b98; color:#e8feff; }
QRadioButton:disabled,QCheckBox:disabled { color:#728291; background:#0a151f; border-color:#1b2a36; }
QRadioButton::indicator,QCheckBox::indicator { width:17px; height:17px; background:#07131d; border:1px solid #526678; }
QRadioButton::indicator { border-radius:9px; }
QRadioButton::indicator:checked { background:#29c9d1; border:4px solid #29c9d1; }
QCheckBox::indicator { border-radius:5px; }
QCheckBox::indicator:checked { background:#20c5cf; border:1px solid #53e0e3; }
QFrame#Card { background:#0e1b28; border-color:#22394a; border-radius:15px; }
QFrame#Inset { background:#0a1621; border-color:#1e3443; border-radius:11px; }
QFrame#Hero { border-radius:16px; border-color:#284353; }
QFrame#AiPanel { background:#091521; border-left-color:#203746; }
QFrame#Sidebar { background:#091521; border-right-color:#203746; }
QFrame#ChatAssistant { background:#101e2b; border-color:#263d4d; border-radius:14px; }
QFrame#ChatUser { background:#0d3039; border-color:#17616b; border-radius:14px; }
QLabel#AssessmentTimer { color:#a7f1f2; background:#102832; border:1px solid #1d6974; border-radius:10px; padding:6px 11px; font-weight:800; }
QProgressBar { background:#101f2b; border:1px solid #1c3040; border-radius:5px; height:8px; }
QProgressBar::chunk { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #1bb9c6,stop:1 #43d7d8); border-radius:4px; }
QScrollBar:vertical { background:#091521; width:9px; margin:3px; }
QScrollBar::handle:vertical { background:#30495a; border-radius:4px; min-height:30px; }
QScrollBar::handle:vertical:hover { background:#25808d; }
QSplitter::handle { background:#152a38; }
QSplitter::handle:hover { background:#237d89; }
QTreeWidget::item:selected { background:#103943; color:#71edf0; }
"""


_LIGHT_COLORS = {
    "#071019":"#f4f6fa", "#09131d":"#e8edf4", "#0d1924":"#ffffff",
    "#08131d":"#f2f5f8", "#101d28":"#ffffff", "#10202c":"#ffffff",
    "#142b38":"#e5eaf1", "#102430":"#e5eaf1", "#073c43":"#d9f3f5",
    "#06323b":"#dcf4f6", "#0a1d28":"#f2f5f8", "#0b202b":"#f2f5f8",
    "#0c2931":"#e7f5f6", "#142633":"#d7dde7", "#314453":"#abb7c7",
    "#20303d":"#d7dde7", "#203543":"#c8d0dc", "#243746":"#c8d0dc",
    "#1b2b39":"#ccd4e0", "#201d17":"#f5f1e8", "#4b3a1e":"#d8c7a4",
    "#e5edf5":"#1d2735", "#f4f8fc":"#182333", "#f2f7fa":"#202b39",
    "#e0e9f1":"#263446", "#a9bac8":"#5b687a", "#aebac6":"#536174",
    "#9eb0bf":"#536174", "#96a6b6":"#647184", "#8fa0af":"#647184",
    "#8294a5":"#657286", "#8798a7":"#5b687a", "#00dce9":"#008e9b",
    "#00d8e7":"#0096a4", "#02dce8":"#008e9b", "#00e5f1":"#007f8b",
    "#00e0ee":"#008e9b", "#087e91":"#087e91", "#087887":"#82cbd1",
    "#075966":"#82cbd1", "#073a42":"#dcf4f6", "#0d93a4":"#0d93a4",
    "#0d0f15":"#f4f6fa", "#171923":"#e8edf4", "#171a24":"#ffffff",
    "#11141c":"#f2f5f8", "#10141b":"#e8edf2", "#1a1d28":"#ffffff",
    "#252733":"#d7dde7", "#252936":"#d7dde7", "#242733":"#d7dde7",
    "#282b36":"#ccd4e0", "#2b2f3c":"#c8d0dc", "#292d3a":"#c8d0dc",
    "#20232e":"#e5eaf1", "#202633":"#e5eaf1", "#353b49":"#abb7c7",
    "#e9edf5":"#1d2735", "#f4f5fa":"#182333", "#f6f7fb":"#182333",
    "#f2f4fa":"#202b39", "#9299a9":"#647184", "#9ba2b1":"#5b687a",
    "#9aa2b3":"#536174", "#a8b2c3":"#536174", "#8790a1":"#5b687a",
    "#7c8495":"#657286", "#7f8798":"#647184", "#778397":"#657286",
    "#073b43":"#d9f3f5", "#063a42":"#dcf4f6", "#10252c":"#e7f5f6",
    "#123a49":"#d9f3f5", "#07333d":"#e2f4f5", "#075664":"#82cbd1",
    "#00d8e7":"#0096a4", "#00dce9":"#008e9b", "#00e0ee":"#008e9b",
    "#00e5f1":"#007f8b", "#05d8e7":"#0096a4",
    "#0b1824":"#f1f4f8", "#0a1621":"#f1f4f8", "#091622":"#f1f4f8",
    "#0e1b28":"#ffffff", "#0e3440":"#d9f3f5", "#102832":"#e2f4f5",
    "#0d3039":"#dcf4f6", "#091521":"#e8edf4", "#101e2b":"#ffffff",
    "#122534":"#ffffff", "#0e1d2a":"#f4f6fa", "#102533":"#e5eaf1",
    "#152c3b":"#e5eaf1", "#0c2631":"#e2f4f5", "#18323a":"#e1e8ef",
    "#0b1925":"#f1f4f8", "#0d1924":"#ffffff", "#103943":"#dcf4f6",
    "#123844":"#d7f1f3", "#12434d":"#dcf4f6", "#263b4c":"#c8d0dc",
    "#203747":"#c8d0dc", "#102430":"#e5eaf1", "#0a151f":"#f1f4f8",
    "#1b2a36":"#c8d0dc", "#07131d":"#f7f9fb", "#526678":"#9da9b8",
    "#29c9d1":"#0096a4", "#0d3039":"#dcf4f6", "#17616b":"#82cbd1",
    "#a7f1f2":"#007f8b", "#101f2b":"#e8edf4", "#1c3040":"#ccd4e0",
    "#1bb9c6":"#0096a4", "#43d7d8":"#008e9b", "#30495a":"#abb7c7",
    "#25808d":"#0d93a4", "#152a38":"#d7dde7", "#237d89":"#087e91",
    "#101d29":"#fffdf9", "#101b25":"#f1ece5", "#0c292f":"#e5f3ef",
    "#132238":"#eae4dc", "#2b3d55":"#d6cec4", "#dbe8f7":"#19262e",
    "#e7edf6":"#17242d", "#f3f5fb":"#17242d", "#eef4ff":"#17242d",
    "#edf8fc":"#17242d", "#65dfb1":"#08784f", "#6fdbd3":"#08747a",
    "#ff9b88":"#a23d32", "#4fe2d5":"#075b64", "#291b20":"#fff0ec", "#663b42":"#d7aaa0",
    "#2a2519":"#fff2db", "#554627":"#d9c49b", "#edc77a":"#775116",
    "#101e2a":"#f7f2e9", "#102632":"#eaf2ef", "#0a3039":"#e2efed",
    "#203642":"#c9d7d4", "#101d29":"#fffdf9",
}


def _light_stylesheet(stylesheet):
    # Replace each source colour once, including explicit white foregrounds.
    stylesheet = re.sub(r"(?<![-\w])color\s*:\s*(?:white|#fff(?:fff)?)(?=\s*[;}])",
                        "color:#1d2735", stylesheet, flags=re.I)
    stylesheet=re.sub(r"#[0-9a-fA-F]{6}\b", lambda m:_LIGHT_COLORS.get(m[0].lower(),m[0]),stylesheet)
    return (stylesheet.replace("#ffffff","#fffdf9").replace("#f4f6fa","#f4f1eb")
            .replace("#e8edf4","#eae5dd").replace("#f2f5f8","#f9f6f0")
            .replace("#1d2735","#17242d"))


def build_stylesheet(theme="dark", scale=100, text_size=13):
    """Build the app-wide palette and scalable base metrics."""
    factor = max(.9, min(1.5, int(scale) / 100))
    size = max(11, min(18, int(text_size)))
    stylesheet = STYLE.replace("* { font-family:'Inter','Segoe UI',sans-serif; color:#e5edf5; font-size:14px; }",
                               f"* {{ font-family:'Inter','Segoe UI',sans-serif; color:#e5edf5; font-size:{size}px; }}",1)
    stylesheet = stylesheet.replace("font-size:13px", f"font-size:{size}px")
    if theme == "light":
        stylesheet = _light_stylesheet(stylesheet)
        stylesheet += """
QMainWindow,QDialog { background-color:#f4f1eb; }
QWidget,QLabel,QCheckBox,QRadioButton { color:#17242d; }
QFrame#Card { background:#fffdf9; border-color:#d6cec4; }
QFrame#Inset,QLineEdit,QTextEdit,QPlainTextEdit,QComboBox { background:#f9f6f0; border-color:#c9c1b7; color:#17242d; }
QTabBar::tab { color:#3d4b54; }
QTabBar::tab:selected { background:#d9f2ef; color:#075b64; }
QMenu,QToolTip { background:#fffdf9; color:#17242d; border:1px solid #c9c1b7; }
QScrollBar:vertical { background:#eee8e0; }
QMessageBox,QMessageBox QLabel { background:#fffdf9; color:#17242d; }
QPushButton:disabled,QCheckBox:disabled,QRadioButton:disabled { color:#52616a; }
QCheckBox,QRadioButton { background:#fffdf9; border:1px solid #d6cec4; color:#17242d; }
QCheckBox:hover,QRadioButton:hover { background:#f1f7f4; border-color:#74aeb0; color:#17242d; }
QCheckBox:checked,QRadioButton:checked { background:#e5f3ef; border-color:#65a8a9; color:#17242d; }
QCheckBox:disabled,QRadioButton:disabled { background:#f3efe9; border-color:#ddd5cb; color:#53616a; }
QCheckBox::indicator,QRadioButton::indicator { background:#fffdf9; border:1px solid #8497a1; }
QCheckBox::indicator:checked,QRadioButton::indicator:checked { background:#1599a5; border-color:#087b87; }
QPushButton:hover,QPushButton#Ghost:hover { color:#17242d; }
QPushButton:disabled,QPushButton#Accent:disabled,QPushButton#Gradient:disabled { background:#ece7df; border:1px solid #d4ccc2; color:#56646c; }
QPushButton#Accent:disabled,QPushButton#Gradient:disabled { background:#dcebe7; border-color:#bfd3cd; color:#50636a; }
"""
    stylesheet = re.sub(r"(\d+(?:\.\d+)?)px", lambda m:f"{max(1,round(float(m.group(1))*factor))}px", stylesheet)
    return stylesheet


def adapt_inline_stylesheet(stylesheet, theme, scale=100):
    if not stylesheet:return stylesheet
    if theme == "light":
        stylesheet = _light_stylesheet(stylesheet)
    factor=max(.9,min(1.5,int(scale)/100))
    stylesheet=re.sub(r"(\d+(?:\.\d+)?)px",lambda m:f"{max(1,round(float(m.group(1))*factor))}px",stylesheet)
    return stylesheet

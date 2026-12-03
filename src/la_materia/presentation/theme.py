"""Enterprise light-neutral QSS theme with discreet green accents and HiDPI support."""

from __future__ import annotations

APP_STYLESHEET = """
QWidget {
    font-family: "Segoe UI", -apple-system, "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    color: #1E252B;
}

QMainWindow, QDialog {
    background-color: #F4F6F8;
}

/* Sidebar */
#SidebarFrame {
    background-color: #172B24;
    border-right: 1px solid #10201B;
}

#BrandTitle {
    color: #FFFFFF;
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.4px;
}

#BrandSubtitle {
    color: #A5C4B8;
    font-size: 11px;
}

QPushButton#NavButton {
    text-align: left;
    padding: 10px 14px;
    border: none;
    border-radius: 6px;
    color: #D9E6E1;
    background-color: transparent;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: #213D33;
    color: #FFFFFF;
}

QPushButton#NavButton[active="true"] {
    background-color: #265947;
    color: #FFFFFF;
    font-weight: 600;
}

#SidebarUserCard {
    background-color: #10201B;
    border-radius: 6px;
    padding: 8px;
}

#SidebarUserName {
    color: #FFFFFF;
    font-weight: 600;
    font-size: 12px;
}

#SidebarUserMeta {
    color: #9FB9AE;
    font-size: 11px;
}

/* Cards and containers */
QFrame#Card, QFrame#KpiCard {
    background-color: #FFFFFF;
    border: 1px solid #DCE2E7;
    border-radius: 8px;
}

QLabel#PageTitle {
    font-size: 20px;
    font-weight: 700;
    color: #162127;
}

QLabel#PageSubtitle {
    font-size: 12px;
    color: #5C6873;
}

QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 600;
    color: #1E252B;
}

QLabel#KpiTitle {
    font-size: 11px;
    font-weight: 600;
    color: #5F6D78;
    text-transform: uppercase;
}

QLabel#KpiValue {
    font-size: 20px;
    font-weight: 700;
    color: #162127;
}

QLabel#KpiAccentValue {
    font-size: 20px;
    font-weight: 700;
    color: #1F5F4A;
}

/* Buttons */
QPushButton {
    background-color: #FFFFFF;
    border: 1px solid #C8D1D9;
    border-radius: 5px;
    padding: 6px 13px;
    color: #1E252B;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #EEF2F5;
    border-color: #AEBBC6;
}

QPushButton:disabled {
    background-color: #EFF2F4;
    color: #96A2AC;
    border-color: #DCE2E7;
}

QPushButton#PrimaryButton {
    background-color: #1F5F4A;
    border: 1px solid #1A503E;
    color: #FFFFFF;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover {
    background-color: #184C3B;
}

QPushButton#PrimaryButton:disabled {
    background-color: #94B3A8;
    border-color: #94B3A8;
    color: #F4F7F6;
}

QPushButton#DangerButton {
    background-color: #FFFFFF;
    border: 1px solid #D9A5A0;
    color: #A6362B;
}

QPushButton#DangerButton:hover {
    background-color: #FDF2F1;
}

QPushButton#WarningButton {
    background-color: #FFF8EB;
    border: 1px solid #E2B86B;
    color: #8A5A0A;
    font-weight: 600;
}

/* Inputs */
QLineEdit, QComboBox, QDateEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox {
    background-color: #FFFFFF;
    border: 1px solid #CBD4DC;
    border-radius: 5px;
    padding: 5px 8px;
    color: #1E252B;
}

QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {
    border: 1px solid #1F5F4A;
}

QLineEdit:read-only, QPlainTextEdit:read-only {
    background-color: #F2F5F7;
    color: #4D5963;
}

/* Tables */
QTableWidget, QTableView {
    background-color: #FFFFFF;
    alternate-background-color: #F9FBFC;
    border: 1px solid #DCE2E7;
    border-radius: 6px;
    gridline-color: #E7ECEF;
    selection-background-color: #E1EFE9;
    selection-color: #14362B;
}

QHeaderView::section {
    background-color: #F0F3F6;
    color: #36424C;
    font-weight: 600;
    font-size: 12px;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid #DCE2E7;
    border-bottom: 1px solid #CBD4DC;
}

/* Tabs */
QTabWidget::pane {
    border: 1px solid #DCE2E7;
    border-radius: 6px;
    background-color: #FFFFFF;
    top: -1px;
}

QTabBar::tab {
    background-color: #EAEFF2;
    color: #4A5661;
    padding: 7px 14px;
    border: 1px solid #DCE2E7;
    border-bottom: none;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    margin-right: 3px;
    font-weight: 500;
}

QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #1F5F4A;
    font-weight: 600;
}

/* Banners */
QLabel#BannerSuccess {
    background-color: #E8F5EE;
    border: 1px solid #B5DCC7;
    color: #17523E;
    border-radius: 5px;
    padding: 8px 12px;
    font-weight: 600;
}

QLabel#BannerWarning {
    background-color: #FFF7E6;
    border: 1px solid #F0D18D;
    color: #825308;
    border-radius: 5px;
    padding: 8px 12px;
    font-weight: 500;
}

QLabel#BannerInfo {
    background-color: #EDF4FA;
    border: 1px solid #BDD7EE;
    color: #1E4A73;
    border-radius: 5px;
    padding: 8px 12px;
}

QLabel#BannerDanger {
    background-color: #FDEEEC;
    border: 1px solid #EAB9B3;
    color: #9A2B20;
    border-radius: 5px;
    padding: 8px 12px;
    font-weight: 500;
}
"""

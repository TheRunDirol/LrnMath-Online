import sys
import ctypes
from pathlib import Path
from PySide6.QtWidgets import QApplication,QDialog,QVBoxLayout,QLabel,QLineEdit,QComboBox,QPushButton,QGridLayout,QHBoxLayout,QRadioButton,QButtonGroup,QFrame,QSizePolicy,QMessageBox
from PySide6.QtCore import QStandardPaths,Qt,QTimer
from PySide6.QtGui import QPalette,QDesktopServices,QIcon,QFont,QFontDatabase
from PySide6.QtCore import QUrl
from database.db import Database
from ui.main_window import MainWindow,SUBJECTS
from ui.online_auth import OnlineAuthDialog
from ui.startup_splash import StartupSplash
from core.online_client import OnlineClient
from core.online_client import OnlineNetworkError, OnlineSessionExpiredError, OnlineAPIError
from ui.style import build_stylesheet
from ui.icons import icon, icon_size
from core.preferences import load_preferences, resolve_theme
from core.runtime_environment import load_runtime_environment
from core.desktop_update import install_required_update
from ui.i18n import install_language_support, language_state, tr

class Welcome(QDialog):
    def __init__(self,db):
        super().__init__(); self.db=db; self.setWindowTitle("Добро пожаловать в LrnMath"); self.setMinimumWidth(440); self.resize(460,510)
        self.name=QLineEdit(db.profile().get("name","Студент")); self.name.hide()
        self.pet=QComboBox(); self.pet.addItems(["Луми","Луна","Искра","Пиксель"]); self.pet.hide()
        self.mode=QComboBox(); self.mode.addItems(["Лёгкий режим","Ускоренный курс","Интенсивный вызов"]); self.mode.hide()
        outer=QVBoxLayout(self); outer.setContentsMargins(20,18,20,18); outer.setSpacing(9); badge=QLabel("ДОБРО ПОЖАЛОВАТЬ В LrnMath"); badge.setObjectName("Eyebrow"); badge.setAlignment(Qt.AlignmentFlag.AlignCenter); outer.addWidget(badge)
        title=QLabel("Выберите вашего ИИ-Питомца и Режим Обучения"); title.setAlignment(Qt.AlignmentFlag.AlignCenter); title.setWordWrap(True); title.setStyleSheet("font-size:18px;font-weight:800"); outer.addWidget(title)
        desc=QLabel("Персональный наставник будет адаптировать математические задачи, отвечать на вопросы и давать подсказки."); desc.setWordWrap(True); desc.setAlignment(Qt.AlignmentFlag.AlignCenter); desc.setObjectName("Muted"); outer.addWidget(desc)
        phead=QLabel("①  ВЫБЕРИТЕ ИИ-КОМПАНЬОНА:"); phead.setObjectName("Eyebrow"); outer.addWidget(phead)
        pets=[("book_open","Луми","Мудрая Сова","Помогает разбирать определения, формулы и доказательства."),("spiral","Луна","Спокойный Спутник","Поддерживает последовательное повторение и закрепление."),("sparkles","Искра","Любознательная Искра","Подсказывает, как перейти от теории к решению задач."),("search","Пиксель","Кот-Исследователь","Любит матрицы, графики, алгоритмы и головоломки.")]
        grid=QGridLayout(); grid.setSpacing(7); group=QButtonGroup(self); group.setExclusive(True)
        current=db.profile().get("pet",""); selected=0
        for i,(icon_name,name,title_text,about) in enumerate(pets):
            button=QPushButton(f"{name}     · {title_text}\n{about}"); button.setIcon(icon(icon_name,20,"#00dce9")); button.setIconSize(icon_size(20)); button.setCheckable(True); button.setMinimumHeight(67); button.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred); button.setStyleSheet("QPushButton{text-align:left;white-space:normal;font-size:10px;padding:8px} QPushButton:checked{background:#123a49;border:1px solid #087e91;color:#f5f7ff}"); group.addButton(button,i); grid.addWidget(button,i//2,i%2); button.clicked.connect(lambda checked,n=name:self._set_combo(self.pet,n))
            if name==current:selected=i
        group.button(selected).setChecked(True); outer.addLayout(grid)
        mhead=QLabel("②  НАСТРОЙКА УРОВНЯ НАГРУЗОК И ЗАДАЧ:"); mhead.setObjectName("Eyebrow"); outer.addWidget(mhead)
        modes=[("Лайт-режим","3 задания в день · Экспресс-повторение формул"),("Университетский курс","5 задач в день · Подготовка к семинарам и экзаменам"),("Интенсивный вызов","10 задач в день · Сложные доказательства и лаборатории")]
        row=QHBoxLayout(); mgroup=QButtonGroup(self); mgroup.setExclusive(True)
        for i,(name,about) in enumerate(modes):
            button=QPushButton(f"{name}\n\n{about}"); button.setCheckable(True); button.setMinimumHeight(77); button.setStyleSheet("QPushButton{text-align:left;white-space:normal;font-size:9px;padding:8px} QPushButton:checked{background:#123a49;border:1px solid #00c9d7}"); mgroup.addButton(button,i); row.addWidget(button); button.clicked.connect(lambda checked,n=name,idx=i:self._set_combo(self.mode,["Лёгкий режим","Ускоренный курс","Интенсивный вызов"][idx]))
        mgroup.button(1).setChecked(True); self.mode.setCurrentIndex(1); outer.addLayout(row)
        start=QPushButton("Начать обучение Высшей Математике"); start.setIcon(icon("arrow_right",18,"#07151b")); start.setObjectName("Gradient"); start.setMinimumHeight(36); start.clicked.connect(self.accept); outer.addWidget(start)

    @staticmethod
    def _set_combo(combo,value):
        if combo.findText(value)>=0:combo.setCurrentText(value)

def main():
    load_runtime_environment()
    app=QApplication(sys.argv); app.setApplicationName("LrnMath"); app.setOrganizationName("LrnMath")
    install_language_support()
    if sys.platform=="win32":
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.CreateMutexW.argtypes=(ctypes.c_void_p,ctypes.c_bool,ctypes.c_wchar_p)
        kernel.CreateMutexW.restype=ctypes.c_void_p
        kernel.SetLastError(0)
        instance_mutex=kernel.CreateMutexW(None,False,"Local\\LrnMath-Desktop")
        if not instance_mutex:raise OSError("Не удалось проверить запущенный экземпляр LrnMath")
        if ctypes.get_last_error()==183:
            QMessageBox.information(None,"LrnMath уже запущен","Откройте уже запущенное приложение через значок в системном трее.")
            return 0
        app.setProperty("_lrnmath_instance_mutex",instance_mutex)
    app.setQuitOnLastWindowClosed(False)
    font_ids=[]
    for weight in ("Regular","Medium","SemiBold","Bold"):
        font_id=QFontDatabase.addApplicationFont(str(Path(__file__).resolve().parent/"assets"/"fonts"/"inter"/f"Inter-{weight}.ttf"))
        if font_id>=0:font_ids.append(font_id)
    app.setProperty("_lrnmath_font_ids",font_ids)
    app_font=QFont("Inter" if font_ids else "Segoe UI",10)
    app_font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(app_font)
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent/"assets/lrnmath.svg")))
    # The first-run dialog must use the same palette as the post-logout dialog.
    app.setStyleSheet(build_stylesheet("dark",100,13))
    update_result = install_required_update()
    if update_result == "installed":
        return 0
    if update_result == "blocked":
        return 1
    db=Database()
    language_state.set_language(load_preferences(db)["language"])
    online=OnlineClient(db)
    cloud_profile=None
    offline_startup=False
    splash=None

    def cached_profile_for_current_session():
        user_id=online.session_user_id()
        if not user_id:return None
        # Open only this session owner's isolated database; never claim legacy data.
        db.activate_user(user_id,claim_legacy=False)
        active_owner=db.get_json_setting("online:active_user_id")
        cached=db.get_json_setting("online:profile",{}) or {}
        if active_owner and str(active_owner)!=user_id:return None
        if not isinstance(cached,dict) or str(cached.get("id") or "")!=user_id:return None
        return cached

    if online.has_session():
        splash=StartupSplash();splash.show()
        try:cloud_profile=splash.call(lambda:online.get_profile(cache=False))
        except OnlineSessionExpiredError:
            # An actually rejected refresh token has already been removed by OnlineClient.
            splash.close();splash=None
        except (OnlineNetworkError,OnlineAPIError) as error:
            status=getattr(error,"status_code",None)
            temporary=(isinstance(error,OnlineNetworkError) or status==429 or (status is not None and status>=500))
            cached=cached_profile_for_current_session() if temporary else None
            if cached and cached.get("onboarding_completed"):
                cloud_profile=cached;offline_startup=True
                QMessageBox.information(None,"Офлайн-режим",
                    "Сервер временно недоступен. Продолжаем с локальными данными этого аккаунта; синхронизация возобновится после восстановления связи.")
            else:
                # Keep the stored session and local data when no verified local profile is available.
                QMessageBox.warning(None,"Не удалось проверить сессию",str(error)[:350])
                db.conn.close();return 1
        except Exception as error:
            QMessageBox.warning(None,"Не удалось проверить сессию",f"Сессия сохранена. Повторите запуск после проверки подключения.\n\n{str(error)[:250]}")
            db.conn.close();return 1
    if not online.has_session():
        if splash:splash.close();splash=None
        if not online.auth_configured:
            QMessageBox.critical(None,"LrnMath Online не настроен","Для запуска Desktop требуется настроенная авторизация Supabase и доступ к API.")
            db.conn.close();return 1
        if not OnlineAuthDialog(online).exec() or not online.has_session():
            db.conn.close();return 0
        splash=StartupSplash();splash.show()
    try:
        if cloud_profile is None:cloud_profile=splash.call(lambda:online.get_profile(cache=False))
    except Exception as error:
        QMessageBox.critical(None,"Не удалось загрузить профиль",f"Проверьте подключение к интернету и повторите вход.\n\n{str(error)[:300]}")
        db.conn.close();return 1
    claim_legacy=False
    if not db.has_user_database(cloud_profile["id"]) and db.legacy_has_learning_data():
        if db.legacy_cached_owner()==str(cloud_profile["id"]):claim_legacy=True
        else:
            answer=QMessageBox.question(None,"Найдены прежние локальные результаты",
                "На устройстве есть локальная история без подтверждённого владельца. Вы подтверждаете, что она принадлежит этому аккаунту, и разрешаете создать его отдельную копию? При отказе исходные данные останутся сохранены, но не будут привязаны или отправлены.",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
            claim_legacy=answer==QMessageBox.StandardButton.Yes
    db.activate_user(cloud_profile["id"],claim_legacy=claim_legacy)
    if not offline_startup:
        # Preserve the server-verified profile before any later startup request can fail.
        db.cache_online_profile(cloud_profile)
    online=OnlineClient(db)
    splash.stage("Будим питомца...",db.profile()["pet"])
    if not cloud_profile.get("onboarding_completed"):
        QMessageBox.information(None,"Завершите профиль","Настройка аккаунта не завершена. Продолжите её на сайте LrnMath.")
        QDesktopServices.openUrl(QUrl(online.website_url+"/login"));online.sign_out();db.conn.close();return 0
    db.seed_topics(SUBJECTS)
    preferences=load_preferences(db)
    system_dark=app.palette().color(QPalette.ColorRole.Window).lightness()<128
    app.setStyleSheet(build_stylesheet(resolve_theme(preferences["theme"],system_dark=system_dark),preferences["scale"],preferences["text_size"]))
    profile_cache=db.get_json_setting("online:profile",{}) or {}
    if offline_startup:
        local_profile=db.profile()
        settings={"pet":local_profile.get("pet"),"preferences":{"desktop_mode":local_profile.get("mode")}}
    else:
        try:settings=splash.call(lambda:online.api_request("GET","/me/settings"))
        except (OnlineNetworkError,OnlineAPIError) as error:
            status=getattr(error,"status_code",None)
            temporary=(isinstance(error,OnlineNetworkError) or status==429 or (status is not None and status>=500))
            if not temporary:
                QMessageBox.warning(None,"Не удалось загрузить настройки",str(error)[:300])
                db.conn.close();return 1
            offline_startup=True
            local_profile=db.profile()
            settings={"pet":local_profile.get("pet"),"preferences":{"desktop_mode":local_profile.get("mode")}}
    pending_pet=db.conn.execute("SELECT 1 FROM online_outbox WHERE synced_at IS NULL AND owner_user_id=? AND event_type IN ('settings','profile') AND json_extract(payload,'$.pet') IS NOT NULL LIMIT 1",(str(cloud_profile["id"]),)).fetchone()
    selected_pet=db.profile()["pet"] if pending_pet else settings.get("pet","Луми")
    db.update_profile(profile_cache.get("username") or "Студент",selected_pet,settings.get("preferences",{}).get("desktop_mode","Ускоренный курс"),sync=False)
    online.offline_mode=offline_startup
    splash.stage("Загружаем ваши занятия...",selected_pet)
    window=MainWindow(db,online_client=online)
    screen=app.primaryScreen(); available=screen.availableGeometry() if screen else None
    if available and not window._window_geometry_restored:
        width=min(1440,max(760,int(available.width()*.94)))
        height=min(900,max(560,int(available.height()*.92)))
        window.resize(width,height)
        window.move(available.x()+(available.width()-width)//2,available.y()+(available.height()-height)//2)
    def replace_after_logout():
        nonlocal window, online, db
        exit_screen=StartupSplash();exit_screen.show();exit_screen.stage("Завершаем сеанс...")
        try: exit_screen.call(online.sign_out)
        except Exception: pass
        exit_screen.close()
        dialog=OnlineAuthDialog(online)
        if not dialog.exec() or not online.has_session():
            app.quit(); return
        transition=StartupSplash();transition.show()
        try:
            profile=transition.call(lambda:online.get_profile(cache=False))
            if not profile.get("onboarding_completed"):
                QMessageBox.information(None,"Завершите настройку","Продолжите onboarding на сайте, затем войдите снова.")
                QDesktopServices.openUrl(QUrl(online.website_url+"/login"));online.sign_out();app.quit();return
            previous_window=window
            candidate_db=Database()
            claim_legacy=False
            if not candidate_db.has_user_database(profile["id"]) and candidate_db.legacy_has_learning_data():
                if candidate_db.legacy_cached_owner()==str(profile["id"]):claim_legacy=True
                else:
                    answer=QMessageBox.question(None,"Найдены прежние локальные результаты",
                        "Подтверждаете, что старая локальная история принадлежит этому аккаунту? Только после подтверждения она будет скопирована в его отдельную базу.",
                        QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
                    claim_legacy=answer==QMessageBox.StandardButton.Yes
            candidate_db.activate_user(profile["id"],claim_legacy=claim_legacy)
            candidate_online=OnlineClient(candidate_db)
            transition.stage("Будим питомца...",candidate_db.profile()["pet"])
            candidate_db.cache_online_profile(profile)
            if not profile.get("onboarding_completed"):
                QMessageBox.information(None,"Завершите настройку","Этот аккаунт ещё не прошёл onboarding. Продолжите настройку на сайте.")
                QDesktopServices.openUrl(QUrl(candidate_online.website_url+"/login"))
                candidate_online.sign_out();candidate_db.conn.close();app.quit();return
            candidate_db.seed_topics(SUBJECTS)
            candidate_settings=transition.call(lambda:candidate_online.api_request("GET","/me/settings"))
            candidate_pending_pet=candidate_db.conn.execute("SELECT 1 FROM online_outbox WHERE synced_at IS NULL AND owner_user_id=? AND event_type IN ('settings','profile') AND json_extract(payload,'$.pet') IS NOT NULL LIMIT 1",(str(profile["id"]),)).fetchone()
            candidate_db.update_profile(profile.get("username") or "Студент",
                candidate_db.profile()["pet"] if candidate_pending_pet else (candidate_settings.get("pet") or "Луми"),
                (candidate_settings.get("preferences") or {}).get("desktop_mode") or "Ускоренный курс",sync=False)
            previous_window._replacing_after_logout=True
            previous_window.close()
            db,online=candidate_db,candidate_online
            window=MainWindow(db,online_client=online)
            window.logoutRequested.connect(lambda:QTimer.singleShot(0,replace_after_logout))
            transition.finish(window)
        except Exception as error:
            transition.close()
            QMessageBox.critical(None,"Не удалось открыть аккаунт",str(error)[:300]);online.sign_out();app.quit()
    window.logoutRequested.connect(lambda:QTimer.singleShot(0,replace_after_logout))
    splash.finish(window)
    result=app.exec(); db.conn.close(); return result

if __name__=="__main__": raise SystemExit(main())

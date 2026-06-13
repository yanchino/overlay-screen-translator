"""MVP экранного переводчика с удобным интерфейсом.

Зависимости:
    pip install mss easyocr deep_translator keyboard numpy opencv-python Pillow pystray

Использование:
    1. Запустите скрипт
    2. В открывшемся окне нажмите "Начать перевод"
    3. Нажмите Alt+Q для выбора области
    4. Окно с переводом появится рядом с курсором
"""

import sys
import threading
import queue
import ctypes
from typing import Tuple, Optional
from PIL import Image as PILImage, ImageDraw, ImageTk
import pystray
from pystray import MenuItem as Item, Menu

import mss
import numpy as np
import easyocr
import keyboard
from deep_translator import GoogleTranslator
import tkinter as tk
from tkinter import ttk, messagebox


# Установка ID приложения для Windows (для правильного отображения иконки в панели задач)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


class TranslationOverlay:
    """Класс для окна перевода с красивым дизайном."""
    
    def __init__(self, root: tk.Tk):
        self.root = root
        self.window = tk.Toplevel(root)
        self.window.overrideredirect(True)
        self.window.attributes('-topmost', True)
        self.window.configure(bg='#2d2d2d')
        self.window.withdraw()  # Изначально прячем окно
        
        self.hide_timer_id = None
        self.topmost_loop_id = None
        
        # Создаем интерфейс
        self._create_ui()
        
        # Обновляем окно, чтобы получить правильный HWND
        self.window.update()
        
        # Применяем Win32 API для топмоста
        self._make_overlay()
    
    def _create_ui(self):
        """Создает красивый интерфейс окна перевода."""
        # Основной контейнер
        main_container = tk.Frame(
            self.window,
            bg='#2d2d2d',
            padx=15,
            pady=12,
            relief='solid',
            borderwidth=1,
            highlightbackground='#007acc',
            highlightthickness=2
        )
        main_container.pack(fill=tk.BOTH, expand=True)
        
        # Заголовок
        title_label = tk.Label(
            main_container,
            text='Перевод',
            bg='#2d2d2d',
            fg='#007acc',
            font=('Segoe UI Semibold', 11)
        )
        title_label.pack(anchor=tk.W, pady=(0, 8))
        
        # Текст перевода
        self.text_label = tk.Label(
            main_container,
            text='',
            bg='#2d2d2d',
            fg='#ffffff',
            font=('Segoe UI', 12),
            wraplength=380,
            justify=tk.LEFT
        )
        self.text_label.pack(anchor=tk.W)
        
        # Инструкция
        hint_label = tk.Label(
            main_container,
            text='Кликните для закрытия',
            bg='#2d2d2d',
            fg='#6c757d',
            font=('Segoe UI', 9)
        )
        hint_label.pack(anchor=tk.W, pady=(8, 0))
        
        # Добавляем закрытие по клику
        def close_on_click(event):
            self.cancel_hide_timer()
            self.hide()
        
        main_container.bind('<Button-1>', close_on_click)
        self.text_label.bind('<Button-1>', close_on_click)
        title_label.bind('<Button-1>', close_on_click)
        hint_label.bind('<Button-1>', close_on_click)
    
    def _make_overlay(self):
        """Делаем окно поверх всего."""
        GWL_EXSTYLE = -20
        WS_EX_TOPMOST = 0x00000008
        
        hwnd = self.window.winfo_id()
        style_ex = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style_ex |= WS_EX_TOPMOST
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style_ex)
    
    def _force_topmost(self):
        """Принудительно поднимает окно поверх всего."""
        hwnd = self.window.winfo_id()
        HWND_TOPMOST = -1
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_SHOWWINDOW = 0x0040
        SWP_NOACTIVATE = 0x0010
        SWP_NOOWNERZORDER = 0x0200
        
        for _ in range(2):
            ctypes.windll.user32.SetWindowPos(
                hwnd,
                HWND_TOPMOST,
                0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW | SWP_NOACTIVATE | SWP_NOOWNERZORDER
            )
    
    def _force_topmost_loop(self, end_time):
        """Периодически поднимает окно поверх всего."""
        current_time = ctypes.windll.kernel32.GetTickCount()
        if current_time < end_time:
            self._force_topmost()
            self.topmost_loop_id = self.root.after(150, self._force_topmost_loop, end_time)
        else:
            self.topmost_loop_id = None
    
    def hide(self):
        """Скрывает окно перевода."""
        self.window.withdraw()
    
    def cancel_hide_timer(self):
        """Отменяет все таймеры."""
        if self.hide_timer_id is not None:
            self.root.after_cancel(self.hide_timer_id)
            self.hide_timer_id = None
        if hasattr(self, 'topmost_loop_id') and self.topmost_loop_id is not None:
            self.root.after_cancel(self.topmost_loop_id)
            self.topmost_loop_id = None
    
    def show(self, text: str, mouse_x: int, mouse_y: int):
        """Показывает окно с переводом."""
        self.cancel_hide_timer()
        self.hide()
        
        self.text_label.config(text=text)
        self.window.update_idletasks()
        
        window_width = self.window.winfo_reqwidth()
        window_height = self.window.winfo_reqheight()
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        
        x = mouse_x + 20
        y = mouse_y + 20
        
        if x + window_width > screen_width - 10:
            x = screen_width - window_width - 10
        if x < 10:
            x = 10
        
        if y + window_height > screen_height - 10:
            y = mouse_y - window_height - 20
            if y + window_height > screen_height - 10:
                y = screen_height - window_height - 10
        if y < 10:
            y = 10
        
        self.window.geometry(f'+{x}+{y}')
        self.window.deiconify()
        self._force_topmost()
        
        end_time = ctypes.windll.kernel32.GetTickCount() + 5000
        self._force_topmost_loop(end_time)
        
        self.hide_timer_id = self.root.after(5000, self.hide)


def select_region_with_mouse(root: tk.Tk) -> Optional[Tuple[int, int, int, int, int, int]]:
    """Выбирает область экрана для перевода."""
    selection_window = tk.Toplevel(root)
    selection_window.attributes('-fullscreen', True)
    selection_window.attributes('-alpha', 0.3)
    selection_window.attributes('-topmost', True)
    selection_window.configure(bg='black')
    selection_window.focus_force()
    selection_window.focus_set()
    
    screenshot = None
    with mss.mss() as sct:
        monitor = sct.monitors[0]
        screenshot = sct.grab(monitor)
        img = PILImage.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")
    
    canvas = tk.Canvas(selection_window, highlightthickness=0, cursor='cross')
    canvas.pack(fill=tk.BOTH, expand=True)
    
    tk_img = ImageTk.PhotoImage(img)
    canvas.create_image(0, 0, image=tk_img, anchor=tk.NW)
    canvas.tk_img = tk_img
    
    selection = {
        'start_x': 0,
        'start_y': 0,
        'end_x': 0,
        'end_y': 0,
        'rect_id': None,
        'done': False
    }
    
    def on_mouse_press(event):
        selection['start_x'] = event.x
        selection['start_y'] = event.y
        selection['rect_id'] = canvas.create_rectangle(
            event.x, event.y, event.x, event.y,
            outline='#007acc',
            width=2,
            dash=(5, 2)
        )
    
    def on_mouse_drag(event):
        selection['end_x'] = event.x
        selection['end_y'] = event.y
        canvas.coords(
            selection['rect_id'],
            selection['start_x'], selection['start_y'],
            event.x, event.y
        )
    
    def on_mouse_release(event):
        selection['end_x'] = event.x
        selection['end_y'] = event.y
        selection['done'] = True
        selection_window.destroy()
    
    canvas.bind('<ButtonPress-1>', on_mouse_press)
    canvas.bind('<B1-Motion>', on_mouse_drag)
    canvas.bind('<ButtonRelease-1>', on_mouse_release)
    
    # Инструкция
    instruction_frame = tk.Frame(canvas, bg='#1e1e1e', padx=20, pady=15)
    instruction_frame.place(relx=0.5, rely=0.1, anchor=tk.CENTER)
    tk.Label(
        instruction_frame,
        text='Выделите область для перевода',
        bg='#1e1e1e',
        fg='#ffffff',
        font=('Segoe UI', 14, 'bold')
    ).pack()
    tk.Label(
        instruction_frame,
        text='(Нажмите и тяните)',
        bg='#1e1e1e',
        fg='#6c757d',
        font=('Segoe UI', 11)
    ).pack(pady=(5, 0))
    
    selection_window.wait_window()
    
    if not selection['done']:
        return None
    
    x = min(selection['start_x'], selection['end_x'])
    y = min(selection['start_y'], selection['end_y'])
    width = abs(selection['end_x'] - selection['start_x'])
    height = abs(selection['end_y'] - selection['start_y'])
    final_mouse_x = selection['end_x']
    final_mouse_y = selection['end_y']
    
    if width == 0 or height == 0:
        width = 300
        height = 100
        x = max(0, final_mouse_x - width // 2)
        y = max(0, final_mouse_y - height // 2)
    
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    if x + width > screen_width:
        x = max(0, screen_width - width)
    if y + height > screen_height:
        y = max(0, screen_height - height)
    
    return x, y, width, height, final_mouse_x, final_mouse_y


def capture_region(region: Tuple[int, int, int, int]) -> np.ndarray:
    """Делает скриншот области."""
    x, y, width, height = region
    with mss.mss() as sct:
        monitor = {'left': x, 'top': y, 'width': width, 'height': height}
        screenshot = sct.grab(monitor)
    image = np.array(screenshot)
    return image[:, :, :3][:, :, ::-1]


def recognize_text(image: np.ndarray, reader: easyocr.Reader) -> str:
    """Распознает текст с помощью EasyOCR."""
    results = reader.readtext(image, detail=0, paragraph=True)
    return ' '.join(results).strip()


def translate_text(text: str) -> str:
    """Переводит текст через Google Translate."""
    if not text:
        return ''
    translator = GoogleTranslator(source='en', target='ru')
    return translator.translate(text)


def process_capture(root: tk.Tk, reader: easyocr.Reader, overlay: TranslationOverlay, status_var: Optional[tk.StringVar] = None):
    """Полный цикл перевода."""
    try:
        if status_var:
            status_var.set('Выберите область...')
        
        result = select_region_with_mouse(root)
        if result is None:
            if status_var:
                status_var.set('Готово')
            return
        
        if status_var:
            status_var.set('Распознавание...')
        
        region = result[:4]
        final_mouse_x, final_mouse_y = result[4], result[5]
        image = capture_region(region)
        text = recognize_text(image, reader)
        
        if not text:
            if status_var:
                status_var.set('Текст не найден')
            return
        
        if status_var:
            status_var.set('Перевод...')
        
        translated = translate_text(text)
        
        print(f'Распознано: {text}')
        print(f'Перевод: {translated}')
        
        overlay.show(translated, final_mouse_x, final_mouse_y)
        
        if status_var:
            status_var.set('Готово')
    except Exception as error:
        print(f'Ошибка: {error}')
        if status_var:
            status_var.set(f'Ошибка: {error}')


class MainWindow:
    """Основное окно приложения."""
    
    def __init__(self):
        self.root = tk.Tk()
        self.root.title('Экранный переводчик')
        self.root.geometry('480x520')
        self.root.configure(bg='#1e1e1e')
        self.root.resizable(False, False)
        
        # Центрируем окно
        self._center_window()
        
        # Переменные
        self.reader = None
        self.overlay = None
        self.request_queue = queue.Queue()
        self.is_running = False
        self.status_animation_index = 0
        self.status_animation_chars = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']
        self.status_animation_running = False
        self.circle_blinking = False
        self.circle_color_index = 0
        
        # Создаем интерфейс
        self._create_ui()
        
        # Инициализируем
        self.root.after(100, self._initialize)
        
        # Обработчик закрытия
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
    
    def _center_window(self):
        """Центрирует окно на экране."""
        self.root.update_idletasks()
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width - self.root.winfo_width()) // 2
        y = (screen_height - self.root.winfo_height()) // 2
        self.root.geometry(f'+{x}+{y}')
    
    def _create_ui(self):
        """Создает красивый интерфейс."""
        # Заголовок
        header_frame = tk.Frame(self.root, bg='#007acc', padx=20, pady=15)
        header_frame.pack(fill=tk.X)
        
        tk.Label(
            header_frame,
            text='📖 Экранный переводчик',
            bg='#007acc',
            fg='#ffffff',
            font=('Segoe UI', 16, 'bold')
        ).pack()
        
        # Основной контент
        content_frame = tk.Frame(self.root, bg='#1e1e1e', padx=30, pady=30)
        content_frame.pack(fill=tk.BOTH, expand=True)
        
        # Описание
        top_row = tk.Frame(content_frame, bg='#1e1e1e')
        top_row.pack(fill=tk.X)
        
        tk.Label(
            top_row,
            text='Добро пожаловать!',
            bg='#1e1e1e',
            fg='#ffffff',
            font=('Segoe UI', 13, 'bold')
        ).pack(anchor=tk.W, side=tk.LEFT)
        
        self.status_circle = tk.Canvas(
            top_row,
            width=20,
            height=20,
            bg='#1e1e1e',
            highlightthickness=0
        )
        self.status_circle.pack(anchor=tk.E, side=tk.RIGHT)
        self.status_circle.create_oval(4, 4, 16, 16, fill='#6c757d', outline='#6c757d')
        
        tk.Label(
            content_frame,
            text='Нажмите Alt+Q для выбора области экрана для перевода.',
            bg='#1e1e1e',
            fg='#6c757d',
            font=('Segoe UI', 11),
            justify=tk.LEFT,
            wraplength=380
        ).pack(anchor=tk.W, pady=(8, 25))
        
        # Горячие клавиши
        hotkey_frame = tk.Frame(content_frame, bg='#2d2d2d', padx=15, pady=15)
        hotkey_frame.pack(fill=tk.X, pady=(0, 20))
        
        tk.Label(
            hotkey_frame,
            text='⌨️ Горячие клавиши',
            bg='#2d2d2d',
            fg='#007acc',
            font=('Segoe UI Semibold', 11)
        ).pack(anchor=tk.W)
        
        tk.Label(
            hotkey_frame,
            text='Alt+Q - выбрать область и перевести',
            bg='#2d2d2d',
            fg='#ffffff',
            font=('Segoe UI', 10)
        ).pack(anchor=tk.W, pady=(8, 0))
        
        # Кнопки
        self.start_button = ttk.Button(
            content_frame,
            text='🚀 Запустить',
            command=self._start,
            state='disabled'
        )
        self.start_button.pack(fill=tk.X, pady=(20, 10))
        
        self.minimize_button = ttk.Button(
            content_frame,
            text='📥 Свернуть в трей',
            command=self._minimize_to_tray,
            state='disabled'
        )
        self.minimize_button.pack(fill=tk.X, pady=(0, 10))
        
        self.exit_button = ttk.Button(
            content_frame,
            text='❌ Выход',
            command=self._quit
        )
        self.exit_button.pack(fill=tk.X)
        
        # Статус
        self.status_var = tk.StringVar(value='Ожидание инициализации...')
        status_frame = tk.Frame(self.root, bg='#2d2d2d', padx=20, pady=15)
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)
        
        self.status_icon = tk.Label(
            status_frame,
            text='',
            bg='#2d2d2d',
            fg='#007acc',
            font=('Segoe UI', 12)
        )
        self.status_icon.pack(side=tk.LEFT, padx=(0, 10))
        
        self.status_label = tk.Label(
            status_frame,
            textvariable=self.status_var,
            bg='#2d2d2d',
            fg='#ffffff',
            font=('Segoe UI', 10)
        )
        self.status_label.pack(anchor=tk.W, fill=tk.X)
    
    def _start_status_animation(self):
        """Запускает анимацию статуса."""
        self.status_animation_running = True
        self._animate_status()
    
    def _stop_status_animation(self):
        """Останавливает анимацию статуса."""
        self.status_animation_running = False
        self.status_icon.config(text='')
    
    def _animate_status(self):
        """Постоянно обновляет анимацию статуса."""
        if self.status_animation_running:
            self.status_icon.config(text=self.status_animation_chars[self.status_animation_index])
            self.status_animation_index = (self.status_animation_index + 1) % len(self.status_animation_chars)
            self.root.after(100, self._animate_status)
    
    def _start_circle_blink(self):
        """Запускает мигание статуса круга."""
        self.circle_blinking = True
        self._blink_circle()
    
    def _stop_circle_blink(self):
        """Останавливает мигание круга."""
        self.circle_blinking = False
        self.status_circle.delete('all')
        self.status_circle.create_oval(4, 4, 16, 16, fill='#007acc', outline='#007acc')
    
    def _blink_circle(self):
        """Мигает круг."""
        if self.circle_blinking:
            colors = ['#007acc', '#00b347']
            color = colors[self.circle_color_index % len(colors)]
            self.status_circle.delete('all')
            self.status_circle.create_oval(4, 4, 16, 16, fill=color, outline=color)
            self.circle_color_index += 1
            self.root.after(500, self._blink_circle)
    
    def _initialize(self):
        """Инициализирует OCR и другие компоненты."""
        self._start_status_animation()
        
        def init_task():
            try:
                self.status_var.set('Инициализация OCR...')
                self.reader = easyocr.Reader(['en'], gpu=False)
                self._stop_status_animation()
                self.status_icon.config(text='✅')
                self.status_circle.delete('all')
                self.status_circle.create_oval(4, 4, 16, 16, fill='#007acc', outline='#007acc')
                self.status_var.set('Готово')
                self.start_button.config(state='normal')
            except Exception as e:
                self._stop_status_animation()
                self.status_icon.config(text='❌')
                self.status_circle.delete('all')
                self.status_circle.create_oval(4, 4, 16, 16, fill='#ff4444', outline='#ff4444')
                self.status_var.set(f'Ошибка инициализации: {e}')
                messagebox.showerror('Ошибка', f'Не удалось инициализировать OCR:\n{e}')
        
        threading.Thread(target=init_task, daemon=True).start()
    
    def _start(self):
        """Запускает обработку горячих клавиш."""
        if self.is_running:
            return
        
        self.is_running = True
        self.overlay = TranslationOverlay(self.root)
        self.start_button.config(state='disabled')
        self.minimize_button.config(state='normal')
        self._start_status_animation()
        self._start_circle_blink()
        self.status_var.set('Работает. Нажмите Alt+Q.')
        
        # Обработчик горячей клавиши
        def on_hotkey():
            self.request_queue.put('capture')
        
        keyboard.add_hotkey('alt+q', on_hotkey)
        
        # Запускаем обработку очереди
        self._process_queue()
    
    def _process_queue(self):
        """Обрабатывает очередь запросов."""
        try:
            while True:
                msg = self.request_queue.get_nowait()
                if msg == 'capture' and self.reader and self.overlay:
                    process_capture(self.root, self.reader, self.overlay, self.status_var)
        except queue.Empty:
            pass
        
        if self.is_running:
            self.root.after(100, self._process_queue)
    
    def _create_tray_icon(self):
        """Создает иконку в системном трее."""
        # Создаем простую иконку
        def create_icon():
            width, height = 64, 64
            image = PILImage.new('RGB', (width, height), '#007acc')
            dc = ImageDraw.Draw(image)
            dc.rectangle([(16, 16), (48, 48)], outline='#ffffff', width=2)
            dc.text((20, 24), 'T', fill='#ffffff')
            return image
        
        def on_quit(icon, item):
            icon.stop()
            self._quit()
        
        def on_show(icon, item):
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        
        menu = Menu(
            Item('Показать', on_show, default=True),
            Item('Выход', on_quit)
        )
        
        icon = pystray.Icon(
            'screen_translator',
            create_icon(),
            'Экранный переводчик',
            menu
        )
        
        # Запускаем трей в отдельном потоке
        threading.Thread(target=icon.run, daemon=True).start()
        return icon
    
    def _minimize_to_tray(self):
        """Скрывает окно в трей."""
        if not hasattr(self, 'tray_icon') or self.tray_icon is None:
            self.tray_icon = self._create_tray_icon()
        self.root.withdraw()
    
    def _quit(self):
        """Закрывает приложение."""
        self.is_running = False
        try:
            if hasattr(self, 'tray_icon') and self.tray_icon is not None:
                self.tray_icon.stop()
        except Exception:
            pass
        self.root.quit()
        self.root.destroy()
        sys.exit(0)
    
    def _on_close(self):
        """Обработчик закрытия окна."""
        if self.is_running:
            self._minimize_to_tray()
        else:
            self._quit()
    
    def run(self):
        """Запускает приложение."""
        self.root.mainloop()


if __name__ == '__main__':
    app = MainWindow()
    app.run()

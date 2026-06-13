# Overlay Screen Translator 🌎🎮

[English](#english) | [Русский](#русский)

---

## Русский

**Overlay Screen Translator** — это легковесная утилита на Python для мгновенного перевода текста с экрана прямо поверх запущенных игр и визуальных новелл (отлично подходит для игр вроде *Бесконечного Лета*, *CTR* и любых других проектов). 

Программа делает скриншот выделенной области, распознает текст с помощью нейросети и выводит перевод в красивом, сквозном оверлее, который не перекрывает управление в игре.

### ✨ Особенности
* **Игровой Оверлей (Win32 API):** Окно с переводом пробивает полноэкранный режим игр, отображается поверх всего и «пропускает» клики мыши сквозь себя (не мешает геймплею).
* **Умное позиционирование:** Перевод автоматически подстраивается под координаты курсора и никогда не улетает за границы экрана.
* **Авто-скрытие:** Окно перевода плавно исчезает само через 5-7 секунд, не захламляя экран.
* **Локальное распознавание:** Использует движок `EasyOCR`, работающий прямо на вашем ПК.

### 🚀 Как запустить (Для разработчиков)
1. Склонируйте репозиторий.
2. Установите зависимости: `pip install -r requirements.txt`.
3. Запустите скрипт: `python screen_translator.py`.
4. Нажмите **Alt + Q**, выделите мышкой область с текстом и подождите секунду.

---

## English

**Overlay Screen Translator** is a lightweight Python utility designed for instant on-screen text translation directly over running games and visual novels. 

It captures a selected screen region, processes the text using optical character recognition (OCR), and displays the translation in a clean, click-through overlay that doesn't disrupt your gameplay.

### ✨ Features
* **True Game Overlay (Win32 API):** The translation window bypasses full-screen restrictions, stays on top, and allows mouse clicks to pass straight through to the game.
* **Smart Positioning:** Automatically calculates window bounds based on your cursor position so text never clips outside your monitor.
* **Auto-Hide:** The overlay automatically hides itself after 5-7 seconds to keep your screen clean.
* **Local OCR:** Powered by `EasyOCR` running locally on your machine.

### 🚀 Quick Start (For Developers)
1. Clone the repository.
2. Install dependencies: `pip install -r requirements.txt`.
3. Run the application: `python screen_translator.py`.
4. Press **Alt + Q**, select the text region with your mouse, and see the magic happen.

---

## 🛠️ Tech Stack / Технологии
* **Python 3**
* **EasyOCR** (Text Recognition / Распознавание текста)
* **Deep Translator** (Translation / Перевод)
* **Tkinter & Win32 API (ctypes)** (GUI & Overlay / Графический интерфейс и оверлей)
* **MSS** (Fast Screenshots / Быстрый захват экрана)
# job-apply-agent

Одна ссылка на вакансию: программа открывает страницу, читает её с экрана, подбирает факты из профиля и заполняет видимые поля. Кнопку отправки всегда нажимает сам пользователь в открытом окне браузера. Скрипт и агент Cursor её не нажимают.

Обычный путь — режим `cursor`. Скрипт сам не вызывает модель. Он пишет задание в файл, агент Cursor делает шаги в браузере моделью из подписки, а проверка `y` / `e` / `n` остаётся в терминале. Провайдеры `openai`, `ollama` и `anthropic` по-прежнему гоняют browser-use напрямую, если в конфиге указан один из них.

## Запуск

Нужен Python 3.11 или новее. Проверка шла на Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config.example.json config.json
cp data/candidate_profile.example.json data/candidate_profile.json
```

`config.example.json` уже ставит `"provider": "cursor"`. Ключ и имя модели для этого режима не нужны.

## Режим Cursor

Откройте эту папку в Cursor и попросите агента: «open this folder in Cursor, ask the agent to run the job-apply loop for <url>, it will read pages and fill forms using Cursor's model, you confirm with y». Агент запускает `python main.py <url>`.

Скрипт пишет `data/cursor_handoff/task.md` и завершается с кодом 2. В задании — ссылка, лист фактов и точный JSON, который нужно положить в `data/cursor_handoff/result.json`. Агент Cursor открывает страницу своими средствами, читает её с экрана и заполняет видимые поля. Скрипт к API модели не обращается. Та же команда запускается снова, скрипт забирает `result.json` и пишет следующий шаг.

1. Шаг `read`: текст страницы, без клика по отправке.
2. `tailor_profile` на машине собирает факты из профиля. Навыки, которые есть в тексте вакансии, стоят первыми.
3. Шаг `fill`: заполнить видимые поля только этими фактами и не нажимать Submit. В `result.json` — список полей.
4. `review` печатает список и ждёт `y`, `e` или `n`. `y` принимает поля и заканчивает запуск. `e` просит правку. `n` останавливает.
5. После `y` скрипт пишет: `All done — submit manually in the browser window` и выходит. Задания на отправку нет. Кнопку Submit в окне браузера нажимает пользователь.

Правка по-прежнему строка `Label: value` или номер поля. Пароль нигде не пишется. Вход пользователь делает сам в открытом окне.

Для прямого режима browser-use нужен ещё `python -m playwright install chromium`. Браузер — Chromium из Playwright. Каталог `data/browser_profile` — постоянный профиль этого режима. Канал `chrome` в browser-use копирует профиль во временную папку, поэтому он не используется.

## Прямая модель

Если `llm.provider` равен `ollama`, `openai` или `anthropic`, `python main.py <url>` сам запускает browser-use с `use_vision=True`. Имя модели — `llm.model` или `JOB_APPLY_LLM_MODEL`. Ollama ключа не требует. `openai` принимает `base_url` совместимого сервера. Ключ читается из `api_key_env`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` или `JOB_APPLY_LLM_API_KEY`.

browser-use 0.13.14 принимает в `Agent` объект с методом `ainvoke`. Готовые классы — `ChatOpenAI`, `ChatOllama`, `ChatAnthropic`. Свой класс с тем же методом тоже подошёл бы, но тогда скрипт сам водил бы браузер и на каждом шаге звал бы модель. Режим `cursor` этого не делает. `llm=None` не отключает модель: библиотека подставляет свой `ChatBrowserUse` и ждёт `BROWSER_USE_API_KEY`.

```bash
python main.py --resume ~/resume.pdf
python main.py https://example.com/jobs/1
```

## Шаги одной заявки в прямом режиме

1. `read_job_page` открывает URL агентом browser-use с `use_vision=True`. Текст берётся с экрана. Действия `extract`, `evaluate` и `find_elements` отключены.
2. `tailor_profile` собирает лист фактов из профиля.
3. `fill_form` заполняет то, что видно на экране, и не нажимает отправку.
4. `review` ждёт `y`, `e` или `n`. `y` принимает поля и заканчивает запуск, `e` правит, `n` останавливает.
5. После `y` окно браузера остаётся открытым, и пользователь сам нажимает отправку.

## Файлы

- `main.py` — команда `python main.py <job_url>`.
- `job_apply/cursor_mode.py` — задание для агента Cursor и приём `result.json`.
- `job_apply/profile.py` — чтение и запись `candidate_profile.json`.
- `job_apply/resume.py` — текст из PDF или DOCX и разбор в поля профиля.
- `job_apply/tailor.py` — лист фактов под текст вакансии.
- `job_apply/llm.py` — сборка модели browser-use для прямого режима.
- `job_apply/browser.py` — браузер с постоянным профилем и чтение страницы.
- `job_apply/fill.py` — заполнение видимых полей. Отправку не нажимает.
- `job_apply/review.py` — вопрос в терминале.
- `job_apply/config.py` — `config.json` и переменные окружения.
- `config.example.json` — образец: провайдер `cursor`.
- `data/candidate_profile.example.json` — образец профиля: имя, образование, опыт, навыки, ссылки.

## Профиль

`data/candidate_profile.json` (его нет в git): `name`, `email`, `phone`, `location`, `links`, `education` (`school`, `degree`, `dates`, `details`), `experience` (`company`, `title`, `dates`, `details`), `skills`, `notes`. `--resume` дописывает пустые поля и новые строки. Уже вписанные контакты не затираются. Весь текст резюме остаётся в `notes`.

## Границы

Одна ссылка за запуск. Вопрос, на который в профиле нет ответа, остаётся пустым. Кнопку отправки всегда нажимает пользователь в видимом окне браузера.

Позже эту папку можно вложить в каталог уже существующего агента правки резюме.

LinkedIn, Indeed, Greenhouse и Lever запрещают такую автоматизацию в своих правилах. Запускайте это на форме, которую вам разрешено заполнять.

Схема взята у [AutoApply](https://github.com/AbhishekMandapmalvi/AutoApply) (локальный профиль и проверка перед отправкой) и [LangHire](https://github.com/jaimaann/LangHire) (browser-use поверх Playwright, поля находятся взглядом, без карты имён полей). Их код не копируется. Профиль здесь JSON, не SQLite.

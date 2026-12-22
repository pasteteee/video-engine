# video-engine

Движок для YouTube-каналов: от аналитики и выбора темы до публикации. Девять агентов передают друг другу файлы серии по строгим JSON-контрактам, владелец канала решает в трёх точках: тема, сценарий, финал. Каналы: Real Story (`channels/realstory`, документальные ролики с озвучкой) и amigurumi.ai (`channels/amigurumi`, шортсы «игрушка вяжется петля за петлёй», формат `build_short`).

План и обоснование инструментов: [Движок канала Real Story: архитектура и инструменты](https://claude.ai/artifact/E3RMnEPNdBExNCehEVBHrT).

## Что уже есть (этап 1, каркас)
| Часть | Где |
|---|---|
| Профиль канала: стиль, правила, голос, лимиты разнообразия, ключи | `channels/<id>/channel.json` |
| Контракты передач (9 схем) | `vengine/schemas/*.schema.json` |
| Проверка схем и ссылок между файлами (факты, источники, медиа, строки, кадры) | `vengine/contracts.py` |
| Библиотека из 32 типа сцен в трёх регистрах | `vengine/scenes.py` |
| Правила разнообразия монтажа | `vengine/variety.py` |
| Линтер ИИ-текста по категориям Wikipedia «Signs of AI writing» | `vengine/ailint.py` |
| Агенты | `.claude/agents/rs-*.md` |
| Оркестратор | `.claude/skills/realstory-engine/SKILL.md` |

## Вязание в кадре (`vengine/crochet`)
Урок вязания: крючок и две руки вяжут кольцо амигуруми и столбики без накида из одной нити. `python -m vengine crochet lesson OUT.mp4 --stitches 6 --size 1080x1920`.

Готовый урок с монтажом и звуком: `python -m vengine crochet show OUT.mp4 --work DIR`. Съёмка сверху над столом, как видит свои руки вязальщица; план (`show.py`) режет симуляцию на кадры урока: сначала сказать, что будет, потом медленно показать, задержаться на результате, повторить быстрее и считать петли. Голос (Gemini TTS) и музыка (Lyria) берутся по `GEMINI_API_KEY`, без ключа выходит немой ролик с титрами; кадр ждёт голос, а не наоборот.

Урок без физики (сценарий): `python -m vengine crochet scripted OUT.mp4 --stitches 6 --size 1080x1920` (`scripted.py`). Кольцо и столбики без накида крупным планом, без рук: крючок и указательный палец рабочей руки. Каждая точка нитки в каждой фазе столбика закреплена за держателем: крючком, кольцом (поворачивается вместе с работой) или пальцем; между фазами точка плавно переходит от одного держателя к другому. Нить двигается только вместе с держателем, готовые столбики не шевелятся, один и тот же вход даёт один и тот же ролик. Фазы названы как у преподавателя (ввести крючок, накид, вытянуть петлю, 2 петли на крючке, накид, протянуть через обе), текущий столбик светлее, первый идёт медленнее. В конце хвостик затягивает кольцо. Проверки: `tests/test_crochet_scripted.py`.

| Что | Как |
|---|---|
| Нить | цепочка звеньев (`rope.py`, `sim.py`): длина звеньев сохраняется, нить не проходит сквозь себя, крючок и пальцы, а при сжатии немного сплющивается |
| Крючок и руки | без физики: они ведут нить по форме петли (`guide.py`, `ringwork.py`), пальцы с суставами подбираются под хват (`hands.py`) |
| Нить не двигается сама | двигается только то, что тянет крючок или палец; готовые петли лежат неподвижно, новая нить приходит из-за кадра через палец (`tests/test_crochet.py`) |
| Затягивание кольца | в конце левая рука берёт хвостик и тянет: нить кольца уходит сквозь петли в хвостик, петли сходятся в круг, не растягиваясь (`RingWork.close`) |
| Руки | цельная ладонь, пальцы отдельными кусками кожи, ногти; размер настоящий относительно нитки (`SCALE` в `lesson.py`) |
| Картинка | свой трассировщик лучей (`render.py`), подписи шагов и сборка mp4 (`lesson.py`) |

## Игрушки из пряжи (`vengine/toys`)
Готовая игрушка, выложенная петля за петлёй по выкройке amikit, её рендер и позы для роликов с игрушками (`channels/amigurumi/stories/`). Проверка вида: `python -m vengine toy still SPEC.json OUT.png`. Нужны numba, scipy (`requirements-yarn.txt`) и amikit (`AMIKIT`).

## Команды
```bash
pip install -r requirements.txt
python -m vengine channels
python -m vengine init realstory bloop --root ./episodes
python -m vengine status ./episodes/bloop
python -m vengine validate ./episodes/bloop
python -m vengine variety ./episodes/bloop/04_shots/shotlist.json --channel realstory
python -m vengine ailint ./episodes/bloop/03_script/script.json
python -m vengine approve ./episodes/bloop script --note "ок, но убрать вторую цитату"
python -m pytest -q
```

## Папка серии
```
01_topic/topic_card.json      тема, сигналы спроса, общеизвестный слой, угол
02_research/findings.json     источники, факты со статусами, свои расчёты, выводы
02_research/media.json        фото/видео/документы с лицензиями и тем, что в кадре
03_script/script.json         строки, эмоции и подача для голоса, крючки, факты
04_shots/shotlist.json        покадровый план: тип сцены, медиа, движение, звук
05_voice/words.json           тайминг слов озвучки
06_render/                    main.mp4, шортсы, обложки
07_qa/qa_report.json          проверки, замечания с таймкодами, вердикт
08_publish/publish.json       что и куда загружено
state.json                    одобрения владельца
```

## Канал амигуруми (формат crochet_lesson)
Ролик без голоса: крючок и руки вяжут в кадре (`vengine/crochet`), подписи называют шаг. Цепочка серии: тема → рендер → QA → публикация.

| Что | Где |
|---|---|
| Профиль канала, цвета, шрифты, CTA | `channels/amigurumi/channel.json`, `brand/BRANDBOOK.md` |
| Движок вязания | `vengine/crochet/` |
| Ролики с игрушками | `channels/amigurumi/stories/`, `vengine/toys/` |
| Каталог моделей: поиск, инфо, 3D-просмотр, загрузка в серию | `vengine/catalog.py`, `catalog` в channel.json |

```bash
python -m vengine catalog search amigurumi goat       # модели каталога amigurumi.ai
python -m vengine catalog info amigurumi goat-sweater-2027      # размер, часы, крючок, пряжа и метры по цветам, ссылки
python -m vengine catalog view amigurumi goat-sweater-2027      # HTML: крутящаяся 3D-модель + инфо
python -m vengine init amigurumi magic-ring           # папка серии
python -m vengine catalog pull <episode> goat-sweater-2027      # спека, GLB, фото, toy_info.json
python -m vengine crochet lesson <episode>/06_render/main.mp4 --stitches 6
python -m vengine validate <episode>
```

## Новый канал
Скопировать `channels/realstory/` в `channels/<id>/`, поменять стиль, правила, голос, папку ключей и лимиты. Код движка не трогать.

## Дальше
Этап 2: YouTube (аналитик и публикатор). Этап 3: темы и планер. Этап 4: исследователь и сценарист. Этап 5: монтаж v2 (компоненты 32 сцен, Gemini Image + Veo). Этап 6: озвучка и QA. Этап 7: пилотная серия.

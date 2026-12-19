# What to say to the user

Good wording matters here: the user must trust that you will not touch their data, and every
question should buy you something. Run `find_caches.py` first — half the questions answer
themselves, and the `RUN`/`LOCK` columns are more reliable than asking.

## Opening (after "I can see it but can't download it")

> Судя по всему, вьювер всё равно скачал модель, чтобы её показать — значит она уже лежит в
> кэше браузера. Достану её оттуда, распакуют и сделаю печатный STL с превью.
>
> Я уже нашёл кэш Яндекс.Браузера — он свежий, модель ваша. Скиньте ссылку на вкладку
> (из неё возьму id модели и впишу в README). Если браузер открыт — ничего, сначала
> попробую так: файлы модели обычно читаются на лету.

Only when the scan actually comes back short:

> Не всё прочиталось: браузер держит часть файлов кэша заблокированными. Закройте его
> полностью — на Windows ещё иконку в трее — и скажите «закрыл». Профиль я не трогаю,
> только копирую нужный файл.

Why this order: asking someone to close their browser for nothing is worse than trying first.

## If they refuse to close the browser

> Тогда второй путь: откройте F12 → Console на странице с моделью и вставьте сниппет,
> который я дам. Он сохранит файл модели прямо со страницы.

(Then `assets/collect_page_sources.js` for metadata, and the fetch-and-download snippet from
`sources-and-console.md` for the mesh.)

## When the cache holds several models

This is the normal case for an active profile, so say it plainly:

> В кэше нашлось 10 моделей Tripo — вы за сессию открывали несколько. Собрал их в одну
> картинку `contact_sheet.png`, посмотрите: под каким номером ваш рюкзак?

Attach or point at the file. Do not ask "which one is yours?" without the picture, and do
not pick by file size.

## Progress (short updates, no essays)

> Кэш нашёл: 433 МБ, 1 386 файлов, браузер ещё работает — попробую без закрытия.
> Нашёл 10 GLB, собрал контактный лист.
> Распаковал meshopt: 3 235 треугольников — это превью-меш сайта, не экспортный.
> Считаю STL под печать — 150 мм, пятно 169×143 мм.

## LOD warning (say it once, at the right moment)

> Одна вещь, которую лучше знать заранее: меш низкополигональный — 3,2 тыс. треугольников.
> На превью он выглядит детально за счёт normal map, но при печати силуэт будет гранёным.
> У Tripo такой размер бывает по двум причинам: либо проект сгенерирован с маленьким
> face_limit (у вас в настройках 3 500), либо вьювер отдал облегчённый меш. В обоих случаях
> экспорт не обязательно будет детальнее — проверьте настройки проекта.

Do not say "это LOD вьювера", если не видел настроек генерации: предел проекта и LOD
выглядят одинаково.

## Sources (prompt, tags, reference art)

> Промпт вытащил с публичной страницы проекта — он лежит в метаданных, вместе с тегами и
> референс-рендером. Сохранил в `sources/`.

If the page has nothing:

> Промпта на странице нет (сайт рисует её скриптами), в кэше его тоже нет — он приходит
> через API. Если хотите, заберём со страницы консольным сниппетом, это минута.

## Final report

> Готово. Папка: `…/Canvas Backpack (Tripo)`
>
> - `model_color.glb` — цветная модель с текстурами (тот же файл, что крутит сайт)
> - `model_150mm.stl` — под печать, 150 мм, пятно 169×143 мм. Меш не замкнут (177
>   оболочек), поэтому объём не считаю: ориентир ~200 г PLA при 2 периметрах, точную цифру
>   даст слайсер. В Bambu Studio: правый клик → Fix model.
> - `preview_color.png` / `preview_color_6.png` — с текстурой
> - `preview_white.png` / `preview_white_6.png` — «под глину», для покраски
> - `viewer.html` — открывается двойным щелчком, крутится мышью
> - `sources/` — что нашлось: ссылка, task id, лист кандидатов
> - `README.txt` — всё это текстом, цифры взяты из измерений
>
> Могу ещё: пересчитать под другой размер, разбить по цветам под AMS, убрать/добавить
> детализацию, сделать базу под фигурку, выгрузить OBJ/FBX.

## Things not to say

- Don't promise "original quality" — say "the same asset the site served", and name the LOD
  when the triangle count is low.
- Don't quote a solid volume for a mesh that is not watertight. Footprint and area are facts;
  a signed volume is fiction.
- Don't call the mesh watertight or repaired if you did not verify it.
- Don't claim the prompt is unavailable if you have not tried both methods.
- Don't say "browser closed, all good" without checking — Yandex runs as `browser.exe` and
  the process is easy to miss.

## When something is impossible

> В этом кэше модели нет — похоже, вьювер подгружает её стримингом по частям. Давайте
> попробуем со страницы: F12 → Console, вставьте этот код, он перехватит загрузку и
> сохранит файл.

Offer the next concrete step instead of a dead end.

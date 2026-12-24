# Публичная версия

Две независимые части:

| Часть | Что делает | Чего не может |
|---|---|---|
| Игра, папка `dist/office` | Гость кормит, укладывает, играет. Прогресс хранится в его браузере | Видеть задачи, запускать работу, принимать её |
| Ящик идей, `ideas.py` | Записывает идею гостя как issue с меткой `guest` | Запускать работу. Этого кода в нём нет |

`game.py` наружу не выставляйте: он запускает Claude и сливает код от вашего имени.

## 1. Только игра

```sh
python3 site/build.py --out ПАПКА_САЙТА/static/office
```

После выкладки сайта игра откроется по адресу `/office/`. Кнопки «Предложить идею» пока не будет.

## 2. Ящик идей в Yandex Cloud

1. На GitHub создайте fine-grained token: доступ только к репозиторию `tiny-office`, из прав только **Issues: Read and write**. Другие права не нужны. Поставьте срок действия.
2. Положите токен в Lockbox (ключ `token`) и дайте сервисному аккаунту функции роль `lockbox.payloadViewer` на этот секрет.
3. Создайте функцию:

```sh
yc serverless function create --name office-ideas
yc serverless function version create --function-name office-ideas \
  --runtime python312 --entrypoint ideas.handler --source-path site/ideas.py \
  --memory 128m --execution-timeout 20s --service-account-id ИД_АККАУНТА \
  --environment IDEAS_REPO=ВЫ/tiny-office,SITE_ORIGIN=https://АДРЕС_САЙТА \
  --secret environment-variable=GITHUB_TOKEN,name=ИМЯ_СЕКРЕТА,key=token
yc serverless function set-scaling-policy office-ideas --tag '$latest' \
  --zone-instances-limit 1 --zone-requests-limit 2
yc serverless function allow-unauthenticated-invoke office-ideas
```

4. Соберите игру с адресом функции и выложите сайт:

```sh
python3 site/build.py --ideas https://functions.yandexcloud.net/ИД_ФУНКЦИИ --out ПАПКА_САЙТА/static/office
```

## Как идея гостя попадает в комнату

1. Гость пишет до 500 знаков. Ссылки на людей, разметка и невидимые символы обезвреживаются.
2. В вашей игре идея появляется в «Идеях» с кнопкой «Разобрать».
3. Claude переписывает её в задачу, вы читаете и правите. Issue перезаписывается одобренным текстом, и только его увидит агент.
4. Дальше как обычно: жилец работает, вы проверяете и принимаете.
5. Соберите и выложите игру ещё раз, чтобы улучшение увидели гости.

## Защита от спама

С одного адреса одна идея в минуту, всего не больше 10 в час и 30 неразобранных. После этого ящик закрывается, пока вы не разберёте. Капчи нет: если спам всё же пойдёт, добавьте её или соберите игру без `--ideas`. Адреса гостей не сохраняются.

# Лира Студия для Android

Это WebView-обёртка вокруг **https://r1aven15.github.io/lira/**.
Приложение требует интернет: Pyodide и редактор загружаются с сайта.

## Скачать APK

Готовый файл лежит в релизе:

**https://github.com/r1aven15/lira/releases/tag/android-v1**

## Подпись

APK подписывается одним постоянным ключом. Отпечаток SHA-256:

```text
0E:7A:B1:51:B7:35:5D:44:23:2B:80:13:2E:3F:B7:62:1A:C5:05:03:32:99:1D:87:BF:9C:2C:C4:F9:D2:9E:1E
```

Ключ хранится только в GitHub Actions secrets. Не меняй его: иначе Android
не поставит обновление поверх установленного приложения.

## Собрать самому

Нужны JDK 17 и Android SDK 34.

```bash
gradle -p android assembleDebug
```

APK появится здесь:

```text
android/app/build/outputs/apk/debug/app-debug.apk
```

## Сборка на GitHub Actions

Workflow `.github/workflows/android.yml` собирает APK при каждом изменении
в `android/` и публикует его в релизе `android-v1`.

## Исходники

- `app/src/main/java/ru/lira/studio/MainActivity.java` — WebView;
- `app/src/main/AndroidManifest.xml` — разрешение интернета и запуск;
- `app/src/main/res/drawable/ic_launcher.xml` — иконка.

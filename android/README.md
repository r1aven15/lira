# Лира Студия для Android

Это WebView-обёртка вокруг **https://r1aven15.github.io/lira/**.
Приложение требует интернет: Pyodide и редактор загружаются с сайта.

## Скачать APK

Готовый файл лежит в релизе:

**https://github.com/r1aven15/lira/releases/tag/android-v1**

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

To generate the icon for Mac:

```
mkdir output

xcrun actool icon.icon \
    --compile output \
    --app-icon icon \
    --include-all-app-icons \
    --enable-on-demand-resources NO \
    --development-region en \
    --target-device mac \
    --minimum-deployment-target 26.0 \
    --platform macosx \
    --output-partial-info-plist output/generated.plist \
    --output-format human-readable-text \
    --notices \
    --warnings \
    --errors
```
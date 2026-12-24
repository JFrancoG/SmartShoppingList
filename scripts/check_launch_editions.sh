#!/bin/bash
# Run only on an isolated iOS simulator. Both editions use the same bundle identifier.
set -euo pipefail

simulator="${1:?Usage: bash scripts/check_launch_editions.sh SIMULATOR_UDID [output-directory]}"
[[ "$simulator" =~ ^[[:xdigit:]]{8}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{12}$ ]] || {
    echo 'Expected a simulator UUID.' >&2
    exit 2
}
output="${2:-$(mktemp -d "${TMPDIR:-/tmp}/smart-list-editions.XXXXXXXX")}"
mkdir -p "$output"
output="$(cd "$output" && pwd)"
echo "Results: $output"
cd "$(dirname "$0")/../ios/SmartShoppingList"

for edition in FreeLaunch Premium; do
    options=(-project SmartShoppingList.xcodeproj -scheme SmartShoppingList
        -destination "platform=iOS Simulator,id=$simulator"
        -derivedDataPath "$output/$edition" -xcconfig "Configurations/$edition.xcconfig")
    for plan in Fast Integration; do
        result="$output/$edition-$plan.xcresult"
        xcodebuild "${options[@]}" -testPlan "$plan" -parallel-testing-enabled NO \
            -resultBundlePath "$result" test
        xcrun xcresulttool get test-results summary --path "$result" | python3 -c '
import json, sys
summary = json.load(sys.stdin)
if (summary["result"] != "Passed" or not summary["passedTests"] or summary["failedTests"]
        or summary["skippedTests"] or summary.get("runtimeWarnings")):
    sys.exit("Review the test bundle for failures, missing coverage or runtime warnings.")
print("Passed", summary["passedTests"], "tests")
'
    done
    xcodebuild "${options[@]}" -configuration Release CODE_SIGNING_ALLOWED=NO build

    # Inspect the linked executable. Disabling creation of the adapter alone can leave it in Release.
    app="$output/$edition/Build/Products/Release-iphonesimulator/SmartShoppingList.app"
    symbols="$output/$edition-storekit.txt"
    xcrun nm -u "$app/SmartShoppingList" | xcrun swift-demangle | grep -F 'StoreKit.' > "$symbols"
    grep -Fq 'StoreKit.AppTransaction.shared' "$symbols" || {
        echo "Missing distribution evidence in $edition" >&2
        exit 1
    }
    for symbol in Product.products Product.purchase AppStore.sync Transaction.updates \
                  Transaction.currentEntitlements Transaction.unfinished; do
        if grep -Fq "StoreKit.$symbol" "$symbols"; then
            [[ "$edition" == Premium ]] || { echo "Unexpected $symbol in free Release" >&2; exit 1; }
        else
            [[ "$edition" == FreeLaunch ]] || { echo "Missing $symbol in Premium Release" >&2; exit 1; }
        fi
    done
    echo "$edition Release passed the StoreKit symbol checks."
done

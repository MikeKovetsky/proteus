#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Route a normal build through the exporter, including on a clean checkout.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
if [ "$#" -eq 0 ] || { [ "$#" -eq 1 ] && [ "$1" = build ]; }; then
    exec "$here/../demo.sh" build
fi
# Other Gradle tasks are a convenience for development in the sibling lab.
lab=$(cd "$here/../../../../minecraft-colony-lab" && pwd)
export JAVA_HOME="$lab/local/tools/jdk-25.jdk/Contents/Home"
export GRADLE_USER_HOME="$lab/local/gradle-home"
cd "$here"
exec "$lab/local/tools/gradle-9.5.0/bin/gradle" --offline --max-workers=2 \
  -Dorg.gradle.java.installations.paths="$JAVA_HOME" "$@"

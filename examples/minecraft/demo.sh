#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Reuse local Java/Fabric tools. Keep all launcher data and saves in this example.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
lab=${MINECRAFT_LAB:-"$root/../minecraft-colony-lab/local"}
cad=${OSS_CAD_SUITE:-"$HOME/oss-cad-suite"}
action=${1:-play}
case "$action" in
    build|verify|engine|play|smoke|startup) ;;
    *) echo "Usage: $0 [build|verify|engine|play|smoke|startup]" >&2; exit 2 ;;
esac

if [[ -d "$lab/tools/jdk-25.jdk/Contents/Home" ]]; then
    export JAVA_HOME="$lab/tools/jdk-25.jdk/Contents/Home"
fi
if [[ -n ${JAVA_HOME:-} ]]; then export PATH="$JAVA_HOME/bin:$PATH"; fi
gradle=gradle
flags=(--no-daemon --max-workers=2 --console=plain)
if [[ -x "$lab/tools/gradle-9.5.0/bin/gradle" ]]; then
    gradle="$lab/tools/gradle-9.5.0/bin/gradle"
    export GRADLE_USER_HOME="$lab/gradle-home"
    flags+=(--offline)
fi
if [[ -n ${JAVA_HOME:-} ]]; then flags+=("-Porg.gradle.java.installations.paths=$JAVA_HOME"); fi
export LEARN_JOBS=2
cd "$root"
jar="$here/build/proteus.jar"
if [[ "$action" != play || ! -f "$jar" ]]; then
    (
        if [[ -f "$cad/environment" ]]; then source "$cad/environment"; fi
        make -C test/synth generic
        python3 -m examples.minecraft.export
    )
    mkdir -p "$here/build"
    if [[ "$action" == engine ]]; then
        # Judge the gate-level simulation without Gradle, Minecraft or a display.
        jar="$here/build/engine.jar"
        classes=$(mktemp -d "$here/build/engine.XXXXXXXX")
        trap 'rm -rf -- "$classes"' EXIT
        src="$here/mod/src/main/java"
        javac -sourcepath "$src" -d "$classes" "$src/proteus/"*.java
        rm -f -- "$here/build/engine.verified.json"
        jar --create --file "$jar" -C "$classes" . -C "$here/mod/src/main/resources" proteus
    else
        "$gradle" -p "$here/mod" "${flags[@]}" build
        python3 - "$here/mod/build/libs" "$jar" <<'PY'
from pathlib import Path
from shutil import copyfile
from sys import argv
from zipfile import ZipFile

def is_mod(path):
    with ZipFile(path) as jar:
        return "fabric.mod.json" in jar.namelist() and "proteus/Race.class" in jar.namelist()

mods = [p for p in Path(argv[1]).glob("*.jar") if is_mod(p)]
if len(mods) != 1:
    raise SystemExit(f"Expected one built Proteus mod, found {mods}")
target = Path(argv[2])
if not target.exists() or target.read_bytes() != mods[0].read_bytes():
    target.with_suffix(".verified.json").unlink(missing_ok=True)
    copyfile(mods[0], target)
print(f"Packaged {argv[2]}")
PY
    fi
fi
case "$action" in
    build) exit 0 ;;
    verify|engine)
        if [[ -f "$cad/environment" ]]; then source "$cad/environment"; fi
        python3 -m unittest examples.minecraft.test_export
        python3 -m examples.minecraft.verify "$jar"
        exit 0 ;;
    smoke)
        mkdir -p "$here/build"
        game=$(mktemp -d "$here/build/playtest.XXXXXXXX")
        flags+=(-Psmoke) ;;
    startup)
        game=$(mktemp -d "$here/build/startup.XXXXXXXX") ;;
    play)
        game="$here/local"
        mkdir -p "$game" ;;
esac
if [[ ! -e "$game/options.txt" ]]; then
    printf '%s\n' 'onboardAccessibility:false' 'soundCategory_master:0.0' 'guiScale:2' \
        'renderDistance:12' 'pauseOnLostFocus:false' 'maxFps:60' 'tutorialStep:none' \
        'maxAnisotropyBit:2' 'renderClouds:"false"' > "$game/options.txt"
fi
echo "Minecraft game directory: $game"
if [[ "$action" == startup ]]; then
    # Test the actual launcher twice, using the same disposable save on both visits.
    for visit in fresh reopen; do
        "$gradle" -p "$here/playtest" "${flags[@]}" "-PgameDir=$game" "-Pvisit=$visit" runClient \
            | tee "$game/$visit.log"
        grep -Fq "PROTEUS_LAUNCH_PASS $visit" "$game/$visit.log"
    done
    exit 0
fi
"$gradle" -p "$here/playtest" "${flags[@]}" "-PgameDir=$game" runClient
if [[ "$action" == smoke ]]; then
    if [[ -f "$cad/environment" ]]; then source "$cad/environment"; fi
    python3 -m examples.minecraft.check_world "$game/logs/latest.log"
fi

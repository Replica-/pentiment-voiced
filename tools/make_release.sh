#!/bin/bash
# make_release.sh <version>: builds dist/pentiment-voiced-<version>.zip. No game files, lines or models go in.
set -e
cd "$(dirname "$0")/.."
name="pentiment-voiced-${1:?give a version, such as 0.1.0}"; out="dist/$name"
[ -e "$out" ] && { echo "$out already exists"; exit 1; }
dotnet build plugin/PentimentVoice -c Release -nologo -v q
# The character recordings are what keep the voices the same for everybody.
cp -r voices/cast/. cast/
mkdir -p "$out/plugin" "$out/tools"
cp setup.cmd setup.ps1 play.cmd progress.cmd scenes.txt requirements.txt README.md THIRD-PARTY.txt "$out/"
cp -r cast "$out/"
cp plugin/PentimentVoice/bin/Release/net6.0/{PentimentVoice,NVorbis}.dll "$out/plugin/"
cp tools/{generate,extract,progress,judge,voice_plain,voice_special,install_voices}.py "$out/tools/"
powershell -NoProfile -Command "Compress-Archive -Path '$out' -DestinationPath 'dist/$name.zip'"
ls -la "dist/$name.zip"

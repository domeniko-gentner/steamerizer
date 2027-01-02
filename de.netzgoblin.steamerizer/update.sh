#!/usr/bin/env bash
kpackagetool6 -t Plasma/Applet -u ../de.netzgoblin.steamerizer
systemctl --user restart plasma-plasmashell

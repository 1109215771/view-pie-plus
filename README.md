# View Pie Plus

A Blender 5.3 add-on extending the native 3D View navigation and shading pies (`~` and `Z`) while preserving default directional gestures.

## Features

- Frame all and toggle Local View, with active-state feedback.
- Align camera to view, frame camera bounds, and select a camera.
- Additional navigation buttons follow the native pie and appear with a brief fade.
- A solid wireframe overlay toggle in the shading pie, with directional flick activation.

## Install

Download `ViewPiePlus_2_5_3.zip` from the release page. In Blender Preferences > Add-ons, choose Install from Disk, select the archive, and enable View Pie Plus.

## Version

2.5.3 fixes extended navigation-pie buttons being obscured by overlapping 3D View panels, including adjacent 3D views. Button state is read from the originating viewport, and panel draw handlers are removed when the pie closes. The existing shading-pie behavior is retained. Targeted Blender version: 5.3.

# Syncthing for Leaf v0.1.2

Syncthing runs on Leaf 1.0, on the Miniloong Pocket 1 and the Anbernic RG DS
Plus.

## New

- There is a package for each device on Leaf 1.0. Setup, the paired status view
  and sharing your Saves folder work the same as on Leaf 0.14.
- On Leaf 0.14 nothing changes, and Pak Rat keeps offering 0.1.1 there.

## Installing by hand

Unzip the file for your device and copy the `Syncthing.pak` folder to your SD
card:

| Device | File | Folder |
| --- | --- | --- |
| Miniloong Pocket 1, Leaf 1.0 | `Syncthing.mlp1-xylem.pak.zip` | `Apps/mlp1/` |
| RG DS Plus, Leaf 1.0 | `Syncthing.rgdsplus-xylem.pak.zip` | `Apps/rgdsplus/` |
| Miniloong Pocket 1, Leaf 0.10 to 0.14 | `Syncthing.mlp1.pak.zip` | `Apps/mlp1/` |

Includes Syncthing v2.1.3. Syncthing is synchronization, not backup: deletions
and corruption can propagate.

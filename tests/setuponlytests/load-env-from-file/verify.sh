mc-image-helper assert propertyEquals --file=server.properties --property=motd --expect=from-env-file
grep -q -- "-Xmx2G -Xms2G" user_jvm_args.txt

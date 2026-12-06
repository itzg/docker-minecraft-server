# server-port must go back to the default once SERVER_PORT is no longer set
mc-image-helper assert propertyEquals --file=server.properties --property=server-port --expect=25565
mc-image-helper assert propertyEquals --file=server.properties --property=rcon.port --expect=25575

# Hello Sense splitter

Lets the Hello Sense and an existing reverse proxy share port 443.

The Sense's TLS handshake is too old for a modern reverse proxy, and it sends no
hostname to route by. This add-on looks at the first TLS record of every
connection on port 443, without decrypting it. A connection whose handshake
exactly matches the Sense's goes to the Hello Sense integration; every other
connection goes to your reverse proxy, byte for byte.

## Setup

1. Move your reverse proxy's HTTPS port off 443 (for example to 8443).
2. Set `proxy_port` to that port, and `sense_port` to the TLS port you gave the
   Hello Sense integration.
3. Start this add-on.

If it stops, nothing answers on 443 until it is running again or your proxy is
moved back to 443.

## Known limitations

Your reverse proxy sees every connection as coming from this add-on, not from
the visitor. If the proxy is in front of Home Assistant, Home Assistant then
treats every visitor as being on your local network: users limited to local
logins can log in from anywhere, and an IP ban would lock everyone out.

If your router can redirect traffic by its source address (destination NAT),
redirect only the Sense's connections to the integration's ports instead and
leave port 443 to your proxy; see the integration's README.

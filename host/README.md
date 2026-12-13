# Host (Linux side)

Everything that runs on the Raspberry Pi / Linux computer:

- **Bluetooth serial** to the Link500MP-MKII (`link500-rfcomm` service)
- **rigctld**: Hamlib TS-2000 emulation, localhost only, port 4532, so several programs share one CAT link
- **dplus**: reads frequency and mode (JTDX → fldigi → rigctld), builds the waterfall and decode data, and serves it to the screen over Wi-Fi
- **systemd units**, started in this order: `link500-rfcomm → radio-rigctld → dplus-serve`

**To add:** the `dplus` source and tests, the systemd unit files, and setup steps.

## Known issue
`dplus` binds its Wi-Fi address only once, at startup. If the network comes up late:
```
sudo systemctl restart dplus-serve.service
```

> Before committing configs, strip out Bluetooth MAC addresses, Wi-Fi passwords and anything that identifies your station.


#!/bin/bash
# Part A: OSPF flaps on the r1-r2 link. BGP should survive via r3.
for i in 1 2 3 4 5; do
  docker exec clab-netmon-r2 ip link set eth1 down
  sleep 40
  docker exec clab-netmon-r2 ip link set eth1 up
  sleep 60
done

# Part B: BGP failures. Isolate r4 longer than the 180s BGP hold time.
for i in 1 2 3; do
  docker exec clab-netmon-r4 ip link set eth1 down
  sleep 240
  docker exec clab-netmon-r4 ip link set eth1 up
  sleep 120
done

# Part C: latency spike on r3 eth1
docker exec clab-netmon-r3 tc qdisc add dev eth1 root netem delay 100ms
sleep 300
docker exec clab-netmon-r3 tc qdisc del dev eth1 root

import time, torch, torch.nn as nn
print("torch", torch.__version__, "hip", torch.version.hip, "cuda_available", torch.cuda.is_available())
if torch.cuda.is_available():
    p = torch.cuda.get_device_properties(0)
    print("device", torch.cuda.get_device_name(0), p.gcnArchName if hasattr(p, "gcnArchName") else "", f"{p.total_memory/2**30:.1f} GiB")

def step(dev):
    torch.manual_seed(0)
    net = nn.Sequential(nn.Linear(512, 256), nn.Tanh(), nn.Linear(256, 256), nn.Tanh(), nn.Linear(256, 64)).to(dev)
    opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    x = torch.randn(4096, 512, device=dev); y = torch.randn(4096, 64, device=dev)
    losses = []
    for _ in range(20):
        loss = (net(x) - y).pow(2).mean(); opt.zero_grad(); loss.backward()
        gn = nn.utils.clip_grad_norm_(net.parameters(), 0.5); opt.step(); losses.append(loss.item())
    return losses[0], losses[-1], float(gn), all(map(lambda v: v == v and abs(v) < 1e6, losses))
for dev in ("cpu", "cuda"):
    if dev == "cuda" and not torch.cuda.is_available():
        continue
    t = time.perf_counter(); r = step(dev); 
    if dev == "cuda": torch.cuda.synchronize()
    print(dev, "loss first %.4f last %.4f gradnorm %.3f finite %s  (%.1fs incl. warm-up)" % (*r, time.perf_counter() - t))

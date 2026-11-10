import subprocess
import yaml
from jinja2 import Template

LAB = 'clab-netmon'
inv = yaml.safe_load(open('inventory.yml'))
tmpl = Template(open('templates/frr.j2').read())

for node, data in inv.items():
    cfg = tmpl.render(**data)
    path = f'data/{node}.conf'
    open(path, 'w').write(cfg)
    c = f'{LAB}-{node}'
    subprocess.run(['docker', 'cp', path, f'{c}:/tmp/cfg.conf'], check=True)
    out = subprocess.run(['docker', 'exec', c, 'vtysh', '-f', '/tmp/cfg.conf'],
                         capture_output=True, text=True)
    print(node, 'OK' if out.returncode == 0 else out.stderr)

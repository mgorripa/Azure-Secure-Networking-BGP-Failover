.PHONY: deploy verify test destroy

deploy:
	sudo containerlab deploy -t lab/topology.clab.yml

verify:
	python3 scripts/failover.py

test:
	python3 -m unittest discover -s tests -v

destroy:
	sudo containerlab destroy -t lab/topology.clab.yml --cleanup

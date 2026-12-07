#!/bin/bash
cd "$(dirname "$0")" && docker compose stop && echo "Zatrzymano. Dane zostają zapisane."

# 5. Climate from Earth Engine, with two rainfall products

Date: 13 December 2026. Status: accepted.

## Context

Dengue follows rain, temperature and humidity by several weeks. Models need daily values for every district from 2006, and a live forecast needs recent values.

On 13 December 2026, CHIRPS v3 ended on 31 October and ERA5-Land on 4 December. CHIRPS uses rain gauges, so it should be better, but it is weeks late.

## Decision

- Average every value over the whole district in Earth Engine. This needs no bulk download, and the CHIRPS website asks automated programs to stay out.
- Use CHIRPS v3 (daily, split by IMERG) for rain, and never mix it with version 2.
- Keep ERA5-Land rain in a separate column. Never fill gaps in one product with the other.
- Use ERA5-Land for temperature and dew point. Humidity comes from their daily means with the Magnus formula.

## Results

From `epinet climate-build`: 7,643 days for 25 districts, with no gaps. Weekly rain from the two products has a median correlation of 0.82. The lowest is 0.66, in Ratnapura.

They can disagree badly in extreme events. For Ratnapura on 25-26 May 2017, CHIRPS gives 225 mm and ERA5-Land gives 29 mm.

## Consequences

- A backtest must not give a model CHIRPS values that were not yet published. The analysis plan must fix the assumed delay of each product.
- Area averages treat empty land and towns the same. Population weighting could be tested later.
- Days are UTC days, which start at 05:30 in Sri Lanka. This matters little for weekly totals.
- Daily CHIRPS values are five-day totals split into days. Weekly or longer totals are more reliable.

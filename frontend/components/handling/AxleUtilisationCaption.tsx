/**
 * What the axle-utilisation chart is plotting, and what it is not.
 *
 * The chart plots the handling model's own figure at each steer point of the step-steer solve. The
 * lap engine publishes a utilisation of its own, measured while solving a lap, and a reader who has
 * seen both pages has no way to tell which one a chart labelled "Axle Utilization" is showing. The
 * caption names the source rather than making the series names longer.
 */
export function AxleUtilisationCaption() {
  return (
    <p className="mt-1 text-xs leading-snug text-gray-500" data-testid="axle-utilisation-caption">
      From the step-steer solve at each steer point: the lateral demand on each axle over the load
      that axle carries. This is the handling model&apos;s utilisation, not the lap engine&apos;s,
      which is measured while solving a lap.
    </p>
  );
}

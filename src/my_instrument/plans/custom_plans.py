"""
Custom scan plans for my_beamline instrument
"""
import bluesky.plans as bp
import bluesky.plan_stubs as bps

def motor_characterization(motor, detector, *, 
                          range_fraction=0.8, 
                          num_points=21,
                          metadata=None):
    """
    Characterize motor response over its full range.
    
    Parameters
    ----------
    motor : ophyd.Motor
        Motor to scan
    detector : ophyd.Device
        Detector to read
    range_fraction : float, optional
        Fraction of motor range to use (default: 0.8)
    num_points : int, optional
        Number of scan points (default: 21)
    metadata : dict, optional
        Additional metadata for the run
    """
    # Get motor limits
    low_limit, high_limit = motor.limits
    
    # Calculate scan range
    center = (high_limit + low_limit) / 2
    full_range = high_limit - low_limit
    scan_range = full_range * range_fraction
    
    start = center - scan_range / 2
    stop = center + scan_range / 2
    
    # Build metadata
    _metadata = {
        'plan_name': 'motor_characterization',
        'motor': motor.name,
        'detector': detector.name,
        'scan_range': [start, stop],
        'motor_limits': [low_limit, high_limit],
        'purpose': f'Characterize {motor.name} response'
    }
    if metadata:
        _metadata.update(metadata)
    
    # Perform the scan
    yield from bp.scan([detector], motor, start, stop, num_points, md=_metadata)


def sample_alignment(sample_motors, detector, *,
                    step_size=0.1, 
                    scan_range=2.0,
                    metadata=None):
    """
    Align sample by scanning each motor individually.
    
    Parameters
    ----------
    sample_motors : list
        List of motors to scan (e.g., [sample_x, sample_y])
    detector : ophyd.Device
        Detector for alignment signal
    step_size : float, optional
        Step size for scanning (default: 0.1)
    scan_range : float, optional
        Total range to scan (default: 2.0)
    metadata : dict, optional
        Additional metadata
    """
    num_points = int(scan_range / step_size) + 1
    half_range = scan_range / 2
    
    results = {}
    
    for motor in sample_motors:
        print(f"Aligning {motor.name}...")
        
        # Build metadata for this motor scan
        _metadata = {
            'plan_name': 'sample_alignment',
            'motor': motor.name,
            'detector': detector.name,
            'alignment_axis': motor.name,
            'purpose': f'Sample alignment scan for {motor.name}'
        }
        if metadata:
            _metadata.update(metadata)
        
        # Scan this motor
        yield from bp.rel_scan([detector], motor, 
                              -half_range, half_range, num_points,
                              md=_metadata)
        
        # Store scan info for reference
        results[motor.name] = {
            'range': [-half_range, half_range],
            'points': num_points,
            'step_size': step_size
        }
    
    print(f"Sample alignment complete for {len(sample_motors)} axes")
    return results


def temperature_series(temperature_controller, temperature_list, 
                      detectors, measurement_plan, *,
                      settle_time=60,
                      metadata=None):
    """
    Perform measurements at different temperatures.
    
    Parameters
    ----------
    temperature_controller : ophyd.Device
        Device to control temperature
    temperature_list : list
        List of temperatures to measure at
    detectors : list
        List of detectors to read
    measurement_plan : callable
        Plan to execute at each temperature
    settle_time : float, optional
        Time to wait after temperature change (default: 60 seconds)
    metadata : dict, optional
        Additional metadata
    """
    # Build metadata
    _metadata = {
        'plan_name': 'temperature_series',
        'temperature_controller': temperature_controller.name,
        'temperature_list': temperature_list,
        'settle_time': settle_time,
        'purpose': 'Temperature-dependent measurements'
    }
    if metadata:
        _metadata.update(metadata)
    
    yield from bps.open_run(md=_metadata)
    
    for i, temp in enumerate(temperature_list):
        print(f"Setting temperature to {temp} ({i+1}/{len(temperature_list)})")
        
        # Set temperature
        yield from bps.mv(temperature_controller, temp)
        
        # Wait for settlement
        if settle_time > 0:
            print(f"Waiting {settle_time}s for temperature to settle...")
            yield from bps.sleep(settle_time)
        
        # Take measurement
        print(f"Taking measurement at {temp}")
        yield from measurement_plan(detectors)
        
    yield from bps.close_run()


def detector_optimization(motor, detector, *,
                         initial_range=2.0,
                         refinement_cycles=2,
                         metadata=None):
    """
    Optimize detector signal by iterative refinement.
    
    This plan:
    1. Does a coarse scan to find approximate peak
    2. Refines the search around the peak
    3. Repeats refinement for better accuracy
    
    Parameters
    ----------
    motor : ophyd.Motor
        Motor to optimize
    detector : ophyd.Device  
        Detector to maximize
    initial_range : float, optional
        Initial scan range (default: 2.0)
    refinement_cycles : int, optional
        Number of refinement cycles (default: 2)  
    metadata : dict, optional
        Additional metadata
    """
    # Build metadata
    _metadata = {
        'plan_name': 'detector_optimization',
        'motor': motor.name,
        'detector': detector.name,
        'initial_range': initial_range,
        'refinement_cycles': refinement_cycles,
        'purpose': f'Optimize {detector.name} signal using {motor.name}'
    }
    if metadata:
        _metadata.update(metadata)
    
    yield from bps.open_run(md=_metadata)
    
    # Initial coarse scan
    current_range = initial_range
    center_pos = motor.position
    
    for cycle in range(refinement_cycles + 1):
        half_range = current_range / 2
        num_points = 11 if cycle == 0 else 21  # More points for refinement
        
        print(f"Optimization cycle {cycle + 1}: range ±{half_range:.3f}")
        
        # Perform scan around current center
        yield from bp.rel_scan([detector], motor,
                              -half_range, half_range, num_points,
                              md={'optimization_cycle': cycle + 1})
        
        # For refinement cycles, narrow the range
        if cycle < refinement_cycles:
            current_range *= 0.3  # Narrow range for next iteration
            # In practice, you'd analyze data to find new center
            # For demo, we'll just use current position
            center_pos = motor.position
    
    yield from bps.close_run()
    print(f"Detector optimization complete")


def batch_sample_measurement(sample_positions, measurement_plan, 
                           position_motors, detectors, *,
                           metadata=None):
    """
    Measure multiple samples at different positions.
    
    Parameters
    ----------
    sample_positions : list of tuples
        List of (x, y, z) positions or (x, y) positions
    measurement_plan : callable
        Plan to execute at each position
    position_motors : list
        Motors for positioning [x_motor, y_motor, z_motor] or [x_motor, y_motor]
    detectors : list
        Detectors to use in measurements
    metadata : dict, optional
        Additional metadata
    """
    # Build metadata
    _metadata = {
        'plan_name': 'batch_sample_measurement',
        'num_samples': len(sample_positions),
        'position_motors': [m.name for m in position_motors],
        'purpose': 'Automated batch sample measurements'
    }
    if metadata:
        _metadata.update(metadata)
    
    yield from bps.open_run(md=_metadata)
    
    for i, position in enumerate(sample_positions):
        print(f"Moving to sample {i+1}/{len(sample_positions)}: {position}")
        
        # Move to sample position
        for motor, pos in zip(position_motors, position):
            yield from bps.mv(motor, pos)
        
        # Add sample metadata
        sample_md = {
            'sample_number': i + 1,
            'sample_position': position,
        }
        
        # Take measurement
        yield from measurement_plan(detectors, md=sample_md)
        
    yield from bps.close_run()
    print(f"Batch measurements complete: {len(sample_positions)} samples")